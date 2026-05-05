import streamlit as st
import re
import graphviz

# ==========================================
# METADADOS (Baseado na Imagem 01)
# ==========================================
SCHEMA = {
    "categoria": ["idcategoria", "descricao"],
    "produto": ["idproduto", "nome", "descricao", "preco", "quantestoque", "categoria_idcategoria"],
    "tipocliente": ["idtipocliente", "descricao"],
    "cliente": ["idcliente", "nome", "email", "nascimento", "senha", "tipocliente_idtipocliente", "dataregistro"],
    "tipoendereco": ["idtipoendereco", "descricao"],
    "endereco": ["idendereco", "enderecopadrao", "logradouro", "numero", "complemento", "bairro", "cidade", "uf", "cep", "tipoendereco_idtipoendereco", "cliente_idcliente"],
    "telefone": ["numero", "cliente_idcliente"],
    "status": ["idstatus", "descricao"],
    "pedido": ["idpedido", "status_idstatus", "datapedido", "valortotalpedido", "cliente_idcliente"],
    "pedido_has_produto": ["idpedidoproduto", "pedido_idpedido", "produto_idproduto", "quantidade", "precounitario"]
}

# ==========================================
# HU1 - PARSER E VALIDAÇÃO
# ==========================================
# ==========================================
# HU1 - PARSER E VALIDAÇÃO (CORRIGIDO)
# ==========================================
class QueryParser:
    def __init__(self, query):
        self.original_query = query
        self.query = re.sub(r'\s+', ' ', query.lower().strip())
        self.select_cols = []
        self.tables = []
        self.joins = []
        self.where_conds = []
        self.errors = []

    def parse(self):
        try:
            # SELECT (pega tudo entre 'select' e 'from')
            select_match = re.search(r'select\s+(.*?)\s+from', self.query)
            
            # FROM (pega apenas o nome da tabela principal)
            from_match = re.search(r'from\s+([a-z0-9_]+)', self.query)
            
            if not select_match or not from_match:
                self.errors.append("Erro de Sintaxe: Cláusulas SELECT ou FROM ausentes/inválidas.")
                return False

            self.select_cols = [col.strip() for col in select_match.group(1).split(',')]
            self.tables.append(from_match.group(1).strip())

            # JOINs (Lê até encontrar outro 'join', um 'where' ou o fim da string '$')
            join_matches = re.finditer(r'join\s+([a-z0-9_]+)\s+on\s+(.*?)(?=\s+join\s+|\s+where\s+|$)', self.query)
            for match in join_matches:
                tabela_join = match.group(1).strip()
                condicao_join = match.group(2).strip()
                self.tables.append(tabela_join)
                self.joins.append({'tabela': tabela_join, 'condicao': condicao_join})

            # WHERE (Lê tudo após o 'where' até o fim)
            where_match = re.search(r'where\s+(.*)$', self.query)
            if where_match:
                self.where_conds = [cond.strip() for cond in re.split(r'\s+and\s+', where_match.group(1))]

            return self.validate()
        except Exception as e:
            self.errors.append(f"Erro no parsing: {str(e)}")
            return False

    def validate(self):
        # Valida tabelas
        for tb in self.tables:
            if tb not in SCHEMA:
                self.errors.append(f"Erro de Validação: A tabela '{tb}' não existe no modelo.")
                return False
        
        # Valida colunas
        for col in self.select_cols:
            if col == "*": continue
            # Remove o prefixo da tabela se existir (ex: cliente.nome -> nome)
            col_name = col.split('.')[-1].strip() if '.' in col else col.strip()
            
            found = any(col_name in SCHEMA[tb] for tb in self.tables)
            if not found:
                self.errors.append(f"Erro de Validação: O atributo '{col_name}' não existe nas tabelas selecionadas.")
                return False
        return True

# ==========================================
# HU2 - ÁLGEBRA RELACIONAL
# ==========================================
def generate_relational_algebra(parser):
    cols = ", ".join(parser.select_cols)
    rel_alg = f"π_{{{cols}}}"
    
    body = parser.tables[0]
    for join in parser.joins:
        body = f"({body} ⋈_{{{join['condicao']}}} {join['tabela']})"
    
    if parser.where_conds:
        conds = " ∧ ".join(parser.where_conds)
        body = f"σ_{{{conds}}}({body})"
        
    return f"{rel_alg}({body})"

# ==========================================
# HU3 & HU4 - GRAFOS DE OPERADORES
# ==========================================
def build_unoptimized_graph(parser):
    dot = graphviz.Digraph(comment='Grafo Nao Otimizado')
    dot.attr(rankdir='BT')

    for tb in parser.tables:
        dot.node(tb, tb, shape='cylinder')

    last_node = parser.tables[0]

    for i, join in enumerate(parser.joins):
        join_node = f"join_{i}"
        dot.node(join_node, f"⋈\n{join['condicao']}", shape='diamond')
        dot.edge(last_node, join_node)
        dot.edge(join['tabela'], join_node)
        last_node = join_node

    if parser.where_conds:
        sel_node = "select_where"
        conds = "\nAND ".join(parser.where_conds)
        dot.node(sel_node, f"σ\n{conds}", shape='box')
        dot.edge(last_node, sel_node)
        last_node = sel_node

    proj_node = "proj_final"
    dot.node(proj_node, f"π\n{', '.join(parser.select_cols)}", shape='ellipse')
    dot.edge(last_node, proj_node)

    return dot

def build_optimized_graph(parser):
    dot = graphviz.Digraph(comment='Grafo Otimizado')
    dot.attr(rankdir='BT')
    
    plan = []
    
    table_nodes = {}
    for tb in parser.tables:
        dot.node(tb, tb, shape='cylinder')
        current_node = tb
        plan.append(f"LER TABELA: {tb}")
        
        tb_conds = [c for c in parser.where_conds if tb in c]
        if tb_conds:
            sel_node = f"sel_{tb}"
            dot.node(sel_node, f"σ\n{', '.join(tb_conds)}", shape='box', style='filled', fillcolor='lightgray')
            dot.edge(current_node, sel_node)
            current_node = sel_node
            plan.append(f"APLICAR SELECAO (σ) em {tb}: {', '.join(tb_conds)}")
            
        table_nodes[tb] = current_node

    last_node = table_nodes[parser.tables[0]]
    for i, join in enumerate(parser.joins):
        join_node = f"join_opt_{i}"
        dot.node(join_node, f"⋈\n{join['condicao']}", shape='diamond', style='filled', fillcolor='lightgray')
        dot.edge(last_node, join_node)
        dot.edge(table_nodes[join['tabela']], join_node)
        last_node = join_node
        plan.append(f"APLICAR JUNCAO (⋈) com {join['tabela']} ON {join['condicao']}")

    proj_node = "proj_opt_final"
    dot.node(proj_node, f"π\n{', '.join(parser.select_cols)}", shape='ellipse', style='filled', fillcolor='lightgray')
    dot.edge(last_node, proj_node)
    plan.append(f"APLICAR PROJECAO (π): {', '.join(parser.select_cols)}")

    return dot, plan

# ==========================================
# INTERFACE GRÁFICA - STREAMLIT
# ==========================================
def main():
    st.set_page_config(page_title="Processador de Consultas SQL", layout="wide")
    
    # CSS para alterar a fonte para Roboto
    st.markdown("""
    <style>
    @import url('https://fonts.googleapis.com/css2?family=Roboto:wght@300;400;700&display=swap');
    
    html, body, [class*="css"]  {
        font-family: 'Roboto', sans-serif !important;
    }
    </style>
    """, unsafe_allow_html=True)

    st.title("Processador de Consultas (SQL para Algebra Relacional)")
    
    st.markdown("""
    **Heuristicas aplicadas:**
    1. Selecoes (σ) empurradas para as folhas (tabelas base) para reduzir tuplas.
    2. Projecoes (π) avaliadas no topo.
    3. Juncoes (⋈) realizadas baseadas nas clausulas ON (evita produto cartesiano).
    """)

    query_input = st.text_area("Digite sua consulta SQL:", 
                               value="SELECT cliente.nome, pedido.valortotalpedido FROM cliente JOIN pedido ON cliente.idcliente = pedido.cliente_idcliente WHERE cliente.idcliente = 1",
                               height=100)

    if st.button("Processar Consulta"):
        parser = QueryParser(query_input)
        
        is_valid = parser.parse()
        
        if not is_valid:
            st.error("\n".join(parser.errors))
        else:
            st.success("Consulta validada com sucesso! Tabelas e Atributos conferem com o Metadados.")
            
            col1, col2 = st.columns(2)
            
            with col1:
                st.subheader("Expressao em Algebra Relacional")
                rel_alg = generate_relational_algebra(parser)
                st.info(rel_alg)

                st.subheader("Grafo de Operadores (Logico/Inicial)")
                st.graphviz_chart(build_unoptimized_graph(parser))

            with col2:
                st.subheader("Grafo Otimizado (Heuristicas Aplicadas)")
                opt_graph, exec_plan = build_optimized_graph(parser)
                st.graphviz_chart(opt_graph)

                st.subheader("Plano de Execucao (Passo a Passo)")
                for step_num, step_desc in enumerate(exec_plan, 1):
                    st.write(f"**Passo {step_num}:** {step_desc}")

if __name__ == "__main__":
    main()