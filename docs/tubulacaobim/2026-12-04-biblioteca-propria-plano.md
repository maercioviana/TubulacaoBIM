# Plano: biblioteca própria (1.1.0)

Desenho aprovado: `2026-12-04-biblioteca-propria-desenho.md`. Execução na própria sessão. Sem git; cópia da 1.0.0 em
`_obra\backup-1.0.0`.

| # | Entrega | Arquivos | Prova |
|---|---|---|---|
| 1 | Núcleo: item validado, gravado, registrado nos catálogos; definição embutida no projeto | `plugins/tubulacao_industrial/meus.py` (+ ganchos em tabelas, modelo, equip, host, rede, visual, tools, ui, listas) | `teste_meus.py` |
| 2 | Ler arquivos 3D em triângulos mm; STEP em processo separado (gmsh) | `tubulacaobim/modelos3d.py`, `main.py` | `teste_meus.py` + 3 STEP do FreeCAD |
| 3 | Cadastro com prévia clicável, gerenciar itens, paletas, aba «Biblioteca» | `tubulacaobim/cadastro.py`, `comandos.py`, `casca.py`, `paineis.py` | `fluxo.py` |
| 4 | Baixar modelos (FreeCAD-library, endereço https, fabricantes) | `tubulacaobim/baixar.py` | recusas sem rede + fluxo |
| 5 | Manual, versão 1.1.0, instalador | `manual/gerar_manual.py`, spec, autoteste | `construir.py` |

Ajuste ao desenho: no suporte marca-se a **face onde o tubo apoia**. Editar um item grava com identificador novo, para
que projetos antigos continuem com a cópia que têm.
