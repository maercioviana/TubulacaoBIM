# SPDX-License-Identifier: GPL-3.0-or-later
"""Tabela única dos comandos: faixa, linha de comando, atalhos novos e manual saem daqui.

Cada comando: (rótulo na faixa, origem, apelido digitável, ícone, atalho novo, o que faz).
Origem: caminho no menu («Menu/Submenu/Ação»), "vista:<nome>" ou "programa:<nome>".
Ícone None = o da própria ação do menu. Atalho "" = a ação mantém o que já tinha.
"""

P = "Extensões/Tubulação/"

_INICIO = [
    ("Início", [
        ("Arquivo", [
            ("Novo", "Arquivo/Novo", "NOVO", "novo", "", "Projeto vazio em uma nova guia."),
            ("Abrir", "Arquivo/Abrir…", "ABRIR", "abrir", "", "Abre um desenho (.igz)."),
            ("Salvar", "Arquivo/Salvar", "SALVAR", "salvar", "", "Grava o projeto."),
            ("Salvar\ncomo", "Arquivo/Salvar como…", "SALVARCOMO", "salvarcomo", "", "Grava com outro nome."),
        ]),
        ("Edição", [
            ("Selecionar", "Ferramentas/Selecionar", "SEL", None, "", "Seleciona linhas, peças e objetos."),
            ("Desfazer", "Editar/Desfazer", "DESFAZER", None, "", "Volta um passo."),
            ("Refazer", "Editar/Refazer", "REFAZER", None, "", "Refaz o passo desfeito."),
            ("Mover", "Ferramentas/Mover", "MOVER", None, "", "Move a seleção; peças e tags acompanham."),
            ("Girar", "Ferramentas/Rotacionar", "GIRAR", None, "", "Gira a seleção."),
            ("Apagar", "Ferramentas/Borracha", "APAGAR", None, "", "Apaga clicando."),
        ]),
        ("Projeto", [
            ("Editor do\nprojeto", P + "Editor do projeto (linhas, equipamentos, instrumentos)…", "EDITOR", "tb_editar",
             "F8", "Árvore com todas as linhas e equipamentos; edita qualquer parâmetro."),
            ("Modalidade", "programa:trocar_modalidade", "MODALIDADE", "modo", "",
             "Troca entre residencial e industrial: faixa, paletas, serviços e biblioteca."),
            ("Assistente", "programa:assistente", "ASSISTENTE", "assistente", "",
             "Liga ou desliga o tutorial flutuante do projeto hidráulico residencial, passo a passo."),
        ]),
    ]),
]
_INTEGRACAO = [
    ("Integração", [
        ("Suíte BIM", [
            ("Central da\nsuíte", "programa:suite", "SUITE", "suite", "",
             "Troca com ArchBIM, EletricaBIM, EstrutCALC e ClashBIM: enviar, receber e conversa direta."),
            ("ArchBIM", "programa:suite_archbim", "ARCHBIM", "arquitetura", "",
             "Recebe a arquitetura aberta no ArchBIM ou manda a tubulação para lá."),
            ("EletricaBIM", "programa:suite_eletrica", "ELETRICABIM", "eletrica", "",
             "Manda a tubulação para o EletricaBIM e traz a elétrica dele."),
            ("EstrutCALC", "programa:suite_estrut", "ESTRUTCALC", "estrutura", "",
             "Traz pilares, vigas e lajes do EstrutCALC; manda a tubulação em IFC."),
            ("ClashBIM", "programa:suite_clash", "CLASHBIM", "choque", "",
             "Manda os IFC da suíte ao ClashBIM e lê os choques com a tubulação."),
        ]),
        ("Arquivos", [
            ("Pasta de\ntroca", "programa:pasta_troca", "TROCA", "importar", "",
             "Abre a pasta comum da suíte (Documentos\\ArchBIM\\Troca)."),
        ]),
    ]),
]
_BIBLIOTECA = [
    ("Biblioteca", [
        ("Meus itens", [
            ("Guardar na\nbiblioteca", "programa:guardar_na_biblioteca", "GUARDAR", "guardar", "Ctrl+Shift+B",
             "Transforma a seleção do desenho em peça, instrumento, suporte ou equipamento."),
            ("Importar\nmodelo", "programa:importar_modelo", "IMPORTARMODELO", "importar", "",
             "Cadastra um arquivo STEP, STL, OBJ, glTF ou COLLADA."),
            ("Minha\nbiblioteca", "programa:minha_biblioteca", "BIBLIOTECA", "biblioteca", "",
             "Insere, edita, duplica e exclui os itens guardados."),
        ]),
        ("Modelos prontos", [
            ("Baixar\nmodelos", "programa:baixar_modelos", "BAIXAR", "baixar", "",
             "Biblioteca do FreeCAD, endereço de arquivo e sites de fabricantes."),
        ]),
    ]),
]
_RESTO = [
    ("Modelar 3D", [
        ("Desenho", [
            ("Linha 3D", "Desenhar/Linha", "L", None, "", "Linhas e faces (estrutura, lajes)."),
            ("Retângulo", "Desenhar/Formas/Retângulo", "RET", None, "", "Faces retangulares."),
            ("Círculo", "Desenhar/Formas/Círculo", "CIRC", None, "", "Faces circulares."),
            ("Empurrar\nPuxar", "Ferramentas/Empurrar / Puxar", "PUXAR", None, "", "Dá volume a uma face."),
            ("Deslocar", "Ferramentas/deslocar", "DESLOCAR", None, "", "Cópia paralela de contorno."),
            ("Escala", "Ferramentas/Escala", "ESCALA", None, "", "Redimensiona a seleção."),
            ("Grupo", "Editar/Criar Grupo", "GRUPO", "grupo", "", "Agrupa a seleção."),
            ("Pintar", "Ferramentas/Pintar", "PINTAR", None, "", "Aplica cor ou material."),
        ]),
        ("Anotar", [
            ("Medir", "Ferramentas/Fita Métrica", "MEDIR", None, "", "Mede e cria guias."),
            ("Cota", "Ferramentas/Dimensão", "COTA", None, "", "Cota no modelo."),
            ("Texto", "Ferramentas/Texto", "TEXTO", None, "", "Anotação com chamada."),
            ("Corte", "Ferramentas/Plano de Seção", "CORTE", None, "", "Plano de seção."),
        ]),
    ]),
    ("Vista", [
        ("Vistas rápidas", [
            ("Isométrica", "vista:iso", "ISOVISTA", "iso", "", "Vista isométrica em projeção paralela."),
            ("Planta", "vista:planta", "PLANTA", "planta", "", "Vista de cima."),
            ("Frente", "vista:frente", "FRENTE", "frente", "", "Vista frontal."),
            ("Lado", "vista:lado", "LADO", "lado", "", "Vista lateral direita."),
        ]),
        ("Navegação", [
            ("Zoom\ntudo", "Câmera/Zoom Extensões", "ZOOM", None, "", "Enquadra todo o desenho."),
            ("Orbitar", "Câmera/Orbitar", "ORBITAR", None, "", "Gira a câmera."),
            ("Mão", "Câmera/Panorâmica", "PAN", None, "", "Arrasta a vista."),
            ("Perspectiva\nParalela", "Câmera/Alternar Perspectiva / Paralela", "PROJECAO", "projecao", "",
             "Alterna a projeção."),
        ]),
        ("Auxílios", [
            ("Grade", "Câmera/Grade de desenho/Grade", "GRADE", "grade", "", "Mostra a grade."),
            ("Raio X", "Câmera/Estilo/Alternar raio-X", "RAIOX", "raiox", "", "Faces translúcidas."),
            ("Preferências", "Janela/Preferências…", "OPCOES", "opcoes", "", "Opções do programa."),
        ]),
    ]),
    ("Ajuda", [
        ("Ajuda", [
            ("Manual do\nusuário", "programa:manual", "MANUAL", "manual", "F1", "Abre o manual em PDF."),
            ("Atalhos", "programa:atalhos", "ATALHOS", "atalhos", "", "Lista de atalhos e comandos."),
            ("Sobre", "programa:sobre", "SOBRE", "sobre", "", "Versão, licença e créditos."),
        ]),
    ]),
]

FAIXA = _INICIO + [
    ("Tubulação", [
        ("Traçado", [
            ("Traçar\ntubulação", P + "Traçar tubulação (3D)", "TUBO", "tb_tracar", "F2",
             "Desenha uma linha clicando os pontos nos eixos X, Y e Z."),
            ("Editar\nlinha", P + "Editar linha selecionada…", "LINHA", "tb_editar", "Shift+F2",
             "Dados, pontos, componentes e spools da linha selecionada."),
            ("Cortar\ntrecho", P + "Cortar e suprimir trecho (marcar no desenho)", "CORTAR", "cortar", "",
             "Marca dois pontos na tubulação e remove o trecho entre eles."),
        ]),
        ("Peças", [
            ("Inserir\npeça", P + "Inserir peça…", "PECA", "tb_inserir", "F4",
             "Válvulas, conexões, flanges e suportes sobre a tubulação."),
            ("Catálogo\nvisual", P + "Catálogo visual de componentes…", "CATALOGO", "catalogo", "Shift+F4",
             "Componentes por especificação, com vista 3D e pontos de ligação."),
            ("Auto\nsuportes", P + "Auto-suportes na linha selecionada", "SUPORTES", "suporte", "",
             "Distribui apoios pelo vão máximo de referência."),
        ]),
        ("Ajustes", [
            ("Nivelar e\nadaptar", P + "Nivelar e adaptar o desenho todo", "NIVELAR", "nivelar", "",
             "Alinha bocais e trechos e refaz reduções e flanges automáticos."),
            ("Completar\ntags", P + "Completar tags", "COMPLETAR", "tag", "", "Cria tags faltantes e corrige repetidas."),
            ("Tabelas", P + "Tabelas de tubulação…", "TABELAS", "tb_tabelas", "",
             "Tabelas dimensionais por norma, com modo de edição."),
        ]),
    ]),
    ("Equipamentos", [
        ("Equipamentos", [
            ("Inserir\nequipamento", P + "Inserir equipamento…", "EQUIP", "tb_equip", "F5",
             "Vasos, tanques, bombas, compressores, trocadores e caldeira."),
            ("Editar\nequipamento", P + "Editar equipamento selecionado…", "EDITEQUIP", "tb_editar", "",
             "Dimensões, bocais e dados de processo."),
            ("Lista de\nequipamentos", P + "Lista de equipamentos…", "EQUIPAMENTOS", "lista", "",
             "Índice e bocais com a linha ligada."),
        ]),
        ("Instrumentos", [
            ("Inserir\ninstrumento", P + "Inserir instrumento…", "INSTR", "tb_instrumento", "F6",
             "Vazão, pressão, temperatura e análise, com tag ISA."),
            ("Lista de\ninstrumentos", P + "Lista de instrumentos…", "INSTRUMENTOS", "lista", "",
             "Índice dos instrumentos do desenho."),
        ]),
    ]),
] + _BIBLIOTECA + [
    ("Calcular", [
        ("Conferência", [
            ("Verificar\no desenho", P + "Verificar o desenho…", "VERIFICAR", "tb_verificar", "Shift+F8",
             "Interferências, juntas, suportes e pontas abertas, com soluções."),
        ]),
        ("Engenharia", [
            ("Engenharia\nda linha", P + "Engenharia da linha (B31.3, hidráulica, spools)…", "ENG", "tb_eng", "",
             "Espessura B31.3, hidráulica, pesos, flexibilidade e spools."),
            ("Simulação\nhidráulica", P + "Simulação hidráulica…", "SIMULAR", "simular", "Shift+F5",
             "Rede de líquido em regime permanente e no tempo."),
        ]),
        ("Listas", [
            ("Lista de\nmateriais", P + "Lista de materiais…", "LM", "tb_lm", "F11", "Quantitativos com exportação CSV."),
            ("Listas e\npesos", P + "Listas de projeto e pesos…", "PESOS", "peso", "",
             "Linhas, válvulas, soldas, suportes, bocais e spools."),
            ("Lista de\ntags", P + "Lista de tags…", "TAGS", "tb_tags", "", "Todas as tags do projeto."),
        ]),
    ]),
    ("Documentos", [
        ("Pranchas", [
            ("Gerar\npranchas", P + "Pranchas (formatos, vistas e carimbo)…", "PRANCHA", "tb_pranchas", "F12",
             "Folhas com várias vistas, carimbo e PDF."),
            ("Compositor\nde folhas", "Arquivo/Compositor de folhas…", "COMPOSITOR", "folha", "",
             "Ajusta as folhas criadas e imprime."),
            ("Isométrico\n(folhas)", P + "Isométrico (folhas)", "ISOMETRICO", "iso", "Shift+F6",
             "Uma folha A3 por linha, com cotas, soldas e materiais."),
            ("Isométrico\n(DXF)", P + "Isométrico (exportar DXF)…", "ISODXF", "dxf", "", "Isométricos em DXF."),
            ("Fluxograma", P + "Fluxograma esquemático…", "FLUXO", "tb_fluxo", "",
             "Fluxograma gerado a partir do desenho 3D."),
        ]),
        ("Trocar arquivos", [
            ("Exportar\nPCF", P + "Exportar PCF (Isogen)…", "PCF", "pcf", "", "Arquivo PCF para isométricos."),
            ("Importar\nDXF", "Arquivo/Importar/AutoCAD DXF (.dxf)…", "IMPDXF", "importar", "", "Traz um desenho DXF."),
            ("Importar\nDWG", "Arquivo/Importar/AutoCAD DWG (.dwg)…", "IMPDWG", "importar", "", "Traz um desenho DWG."),
            ("Vista em\nDXF", "Arquivo/Exportar/Visualização atual como DXF…", "EXPDXF", "dxf", "",
             "Exporta a vista atual."),
            ("Imagem", "Arquivo/Exportar/Imagem (PNG / JPG)…", "IMAGEM", "imagem", "", "Foto da vista atual."),
        ]),
    ]),
] + _INTEGRACAO + _RESTO

# Modalidade residencial (NBR 5626 / NBR 8160): traçar já no serviço certo, louças e caixas, sem B31.3, PCF e fluxograma
FAIXA_RES = _INICIO + [
    ("Água", [
        ("Água fria", [
            ("PVC soldável\n(marrom)", "programa:tracar_af", "AF", "agua", "F2",
             "Traça água fria em PVC soldável marrom (NBR 5648); joelhos e tês saem sozinhos."),
            ("PVC roscável\n(branco)", "programa:tracar_afr", "AFR", "rosca", "",
             "Traça água fria em PVC roscável (linha branca)."),
        ]),
        ("Água quente", [
            ("CPVC\nsoldável", "programa:tracar_aq", "AQ", "aguaquente", "", "Traça água quente em CPVC (NBR 15884)."),
            ("PP-R\ntermofusão", "programa:tracar_ppr", "PPR", "aguaquente", "", "Traça água quente em PP-R (NBR 15813)."),
            ("Cobre", "programa:tracar_cobre", "COBRE", "aguaquente", "", "Traça água quente em cobre (NBR 13206)."),
        ]),
        ("Linha", [
            ("Editar\nlinha", P + "Editar linha selecionada…", "LINHA", "tb_editar", "Shift+F2",
             "Dados, pontos, peças e pontas da linha selecionada."),
            ("Cortar\ntrecho", P + "Cortar e suprimir trecho (marcar no desenho)", "CORTAR", "cortar", "",
             "Marca dois pontos na tubulação e remove o trecho entre eles."),
        ]),
    ]),
    ("Esgoto", [
        ("Traçado", [
            ("Esgoto\nsanitário", "programa:tracar_esg", "ESG", "esgoto", "Shift+F3",
             "Traça esgoto em PVC (NBR 5688, DN 40 a 200); declive mínimo conferido pela NBR 8160."),
            ("Ventilação", "programa:tracar_vent", "VENT", "ventilacao", "", "Coluna e ramal de ventilação (DN 50/75)."),
            ("Águas\npluviais", "programa:tracar_pluv", "PLUV", "esgoto", "", "Condutores e coletores de águas pluviais."),
        ]),
        ("Caixas", [
            ("Caixa de\ngordura", "programa:caixa_gordura", "CG", "caixa", "", "Caixa de gordura com septo (NBR 8160)."),
            ("Caixa de\ninspeção", "programa:caixa_inspecao", "CI", "caixa", "", "Caixa de inspeção / passagem 60 × 60 cm."),
            ("Caixa\nsifonada", "programa:caixa_sifonada", "CS", "caixa", "", "Caixa sifonada 150 × 150 mm com grelha."),
        ]),
    ]),
    ("Peças e louças", [
        ("Peças", [
            ("Inserir\npeça", P + "Inserir peça…", "PECA", "tb_inserir", "F4",
             "Luvas, uniões, conexões azuis, registros, hidrômetro, terminais, louças e caixas."),
            ("Louças e\nmetais", P + "Inserir equipamento…", "EQUIP", "loucas", "F5",
             "Bacia com válvula de descarga, pia e lavatório com torneira, válvula e sifão, caixas."),
            ("Catálogo\nvisual", P + "Catálogo visual de componentes…", "CATALOGO", "catalogo", "Shift+F4",
             "Componentes por especificação, com vista 3D e pontos de ligação."),
            ("Editar\nlouça/caixa", P + "Editar equipamento selecionado…", "EDITEQUIP", "tb_editar", "",
             "Tamanho, posição e bocais da louça ou caixa."),
        ]),
        ("Ajustes", [
            ("Auto\nsuportes", P + "Auto-suportes na linha selecionada", "SUPORTES", "suporte", "",
             "Distribui abraçadeiras pelo vão máximo de referência."),
            ("Completar\ntags", P + "Completar tags", "COMPLETAR", "tag", "", "Cria tags faltantes e corrige repetidas."),
            ("Tabelas", P + "Tabelas de tubulação…", "TABELAS", "tb_tabelas", "",
             "Tabelas dimensionais por norma, com modo de edição."),
        ]),
    ]),
] + _BIBLIOTECA + [
    ("Calcular", [
        ("Conferência", [
            ("Verificar\no desenho", P + "Verificar o desenho…", "VERIFICAR", "tb_verificar", "Shift+F8",
             "Declive do esgoto (NBR 8160), juntas, pontas abertas e interferências, com soluções."),
        ]),
        ("Listas", [
            ("Lista de\nmateriais", P + "Lista de materiais…", "LM", "tb_lm", "F11",
             "Tubos, joelhos, tês, registros e louças com exportação CSV."),
            ("Lista de\ntags", P + "Lista de tags…", "TAGS", "tb_tags", "", "Todas as tags do projeto."),
        ]),
    ]),
    ("Documentos", [
        ("Pranchas", [
            ("Gerar\npranchas", P + "Pranchas (formatos, vistas e carimbo)…", "PRANCHA", "tb_pranchas", "F12",
             "Folhas com várias vistas, carimbo e PDF."),
            ("Compositor\nde folhas", "Arquivo/Compositor de folhas…", "COMPOSITOR", "folha", "",
             "Ajusta as folhas criadas e imprime."),
            ("Isométrico\n(folhas)", P + "Isométrico (folhas)", "ISOMETRICO", "iso", "Shift+F6",
             "Uma folha A3 por linha, com cotas e materiais."),
        ]),
        ("Trocar arquivos", [
            ("Importar\nDXF", "Arquivo/Importar/AutoCAD DXF (.dxf)…", "IMPDXF", "importar", "", "Traz a planta em DXF."),
            ("Importar\nDWG", "Arquivo/Importar/AutoCAD DWG (.dwg)…", "IMPDWG", "importar", "", "Traz a planta em DWG."),
            ("Vista em\nDXF", "Arquivo/Exportar/Visualização atual como DXF…", "EXPDXF", "dxf", "",
             "Exporta a vista atual."),
            ("Imagem", "Arquivo/Exportar/Imagem (PNG / JPG)…", "IMAGEM", "imagem", "", "Foto da vista atual."),
        ]),
    ]),
] + _INTEGRACAO + _RESTO


def faixa(modo):
    return FAIXA_RES if modo == "residencial" else FAIXA


def todos():
    """Todos os comandos das duas faixas, sem repetir apelido."""
    vistos = set()
    for faixa_ in (FAIXA, FAIXA_RES):
        for aba, grupos in faixa_:
            for grupo, itens in grupos:
                for c in itens:
                    if c[2] not in vistos:
                        vistos.add(c[2])
                        yield (aba, grupo) + c
