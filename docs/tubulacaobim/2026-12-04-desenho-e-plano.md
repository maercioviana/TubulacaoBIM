# TubulacaoBIM 1.0.0 — desenho e plano

## Intenção
Programa de tubulação industrial para Windows, independente do IngeTrazo instalado, feito a partir do plugin
`tubulacao_industrial` e com a organização de tela do EletricaBIM. Aprovado em 04/12/2026 ("Sim, caminho A").

## Caminhos considerados
| Caminho | Troca |
|---|---|
| **A. Código do IngeTrazo v0.6.4.2 com o plugin embutido (escolhido)** | Todas as funções já na 1.0; grande; 3D igual ao do IngeTrazo |
| B. Programa do zero, como o EletricaBIM | Menor e sob controle; várias fases |
| C. Copiar o IngeTrazo instalado | Rápido; divide configurações e mantém o nome dele |

## Desenho
- Identidade própria: nome, ícone, registro, pastas de dados, instância única. Não toca no IngeTrazo do usuário.
- Plugin em `plugins/tubulacao_industrial`. Plugins da pasta do usuário do IngeTrazo não são carregados.
- Casca: faixa por abas no topo; navegador e propriedades à esquerda; desenho no centro; paleta de peças à
  direita; barra de comando embaixo.
- Cores: marinho #14294A, azul médio #2F5C9E, manteiga #FBF4DF, caramelo #B7773D / claro #E2B885, branco.
- Interface em português do Brasil. GPL-3.0-or-later.
- Entrega em `C:\temp\TubulacaoBIM`: `instalador\`, `manual\`, `codigo-fonte\`.

## Fora do escopo
Importar SketchUp (a biblioteca vem do GitHub, download não pedido); IFC de entrega (`ifcopenshell`);
motor Rust (o programa usa o motor Python); associação de arquivos `.igz` (continua com o IngeTrazo).

## Plano (execução nesta sessão)
1. Ambiente: venv 3.13 em `_obra\venv`; do PyPI: PySide6<6.12, numpy, ezdxf, manifold3d, truststore,
   pyinstaller, pytest. Prova: o programa abre pelo código-fonte.
2. Identidade e plugin embutido. Prova: `tests_tubulacaobim` (pastas, nome, plugin carregado) e os 8 testes do plugin.
3. Casca e tema. Prova: teste que abre a janela, confere abas e que todo comando da faixa chama uma ação existente;
   capturas de tela em 1366×768 e 1920×1080.
4. Fluxo real: traçar linha, inserir peça, equipamento, verificar, lista, isométrico, prancha em PDF, salvar e reabrir.
5. Instalador NSIS; autoteste do pacote; instalação silenciosa em pasta de teste.
6. Manual HTML + PDF com capturas reais, esquemas, atalhos conferidos no código, todas as funções.

## O que mais pode dar errado (vira teste ou conferência)
Tela baixa (768 px) empurrando a janela; caminho com acento; abrir desenho feito no IngeTrazo com o plugin;
`openskp` ausente derrubando a abertura; atalho citado no manual que não existe.
