# TubulacaoBIM 1.1.0: biblioteca própria e modelos prontos (desenho)

Situação: **aprovado e implementado** (1.1.0). Data: 04/12/2026.

Diferenças na execução: o item é gravado em `item.json.gz` (malha junto) mais o arquivo original; a miniatura é gerada
na hora. No suporte marca-se a face onde o tubo apoia. Endereço colado aceita GLB, não glTF com arquivos separados.

## Intenção
O usuário quer desenhar ou modelar um equipamento, instrumento ou peça de tubulação, guardá-lo na biblioteca do
programa e usá-lo nos projetos; e quer baixar modelos prontos para o mesmo fim. Escolha dele: **peça inteligente**
(conexões, tag e listas), não apenas modelo 3D.

## O que muda para quem usa
1. Modela (aba Modelar 3D) ou importa um arquivo, seleciona e usa **Guardar na biblioteca**.
2. Cadastro: nome, descrição para a lista de materiais, tipo, prefixo da tag, unidade (para STL/OBJ), massa opcional.
3. Marca as conexões clicando na face: o programa acha o centro e a direção; o usuário informa DN e classe.
   Os números podem ser corrigidos à mão.
4. O item aparece nas paletas, no grupo «Minha biblioteca», com miniatura. Dá para editar, duplicar e excluir.

| Tipo | Conexões marcadas | No projeto |
|---|---|---|
| Equipamento | 1 ou mais bocais | como os equipamentos do programa: tubulação liga nos bocais, tag, listas; escala uniforme |
| Peça em linha (válvula, filtro…) | 2, alinhadas | corta o tubo, ocupa o face a face, tag e lista; opção flangeada (o programa põe os contraflanges) |
| Instrumento em linha | 2, alinhadas | igual à peça em linha, com balão e lista de instrumentos |
| Instrumento de tomada | 1 (base) | assenta sobre o tubo, com balão |
| Suporte | 1 (eixo do tubo) | tamanho fixo (não estica até o piso) |

Equipamento tem uma **função na simulação**: sem função, bomba (N1 sucção, N2 descarga) ou tanque/vaso.

## Modelos prontos
Janela **Baixar modelos**:
- navegar nas pastas de tubulação da biblioteca do FreeCAD (CC-BY 3.0) e baixar um arquivo por clique;
- colar o endereço de um arquivo (https; STEP, STL, OBJ, glTF);
- atalhos que abrem no navegador sites de fabricantes.

Todo arquivo baixado passa pelo mesmo cadastro. Autor, licença e endereço de origem ficam gravados no item.

**Limite constatado:** a biblioteca do FreeCAD é fraca em tubulação. Nas pastas lidas há 8 famílias em
«Pipes and tubes», um filtro/conexão (Racor), uma redução em HVAC e uma pasta de bomba vertical; nenhuma pasta
de válvulas foi vista (várias subpastas não foram lidas). A fonte principal de modelos de qualidade continuará sendo
o fabricante (em geral STEP), baixado pelo usuário e importado.

## Caminhos considerados
**Como o item entra no programa**
1. **(escolhido)** Registrar os itens do usuário nos catálogos do plugin ao carregar: paletas, inserção, listas,
   verificação e desenhos reaproveitam o que existe; ajustes pontuais onde o código decide pelo tipo.
2. Sistema paralelo, com ferramenta de inserção e listas próprias: duplica quase tudo.
3. Só «Minha Biblioteca» do programa-base com anotações: não conecta a tubulação.

**Como ler STEP**
1. **(escolhido)** `gmsh` 4.15.2 (PyPI, GPL v2 ou posterior, 42 MB, sem outras dependências): lê STEP e devolve a
   malha. Cores do arquivo podem se perder (não conferido).
2. `cadquery-ocp-novtk` (PyPI, Apache-2.0, 48 MB): mais controle, bem mais código.
3. Sem STEP: só STL/OBJ/glTF/COLLADA. Deixaria de fora a maioria dos modelos de fabricantes.

## Decisões técnicas
- Itens em `%APPDATA%\TubulacaoBIM\biblioteca\<id>\`: `item.json`, malha compactada (mm), miniatura, arquivo original.
- **A definição usada é copiada para dentro do projeto**: o `.igz` abre em outro computador sem a biblioteca.
  Editar o item da biblioteca não altera projetos antigos.
- Arquivo baixado é dado não confiável: só https, extensões da lista, teto de 50 MB, nada é executado;
  ids gerados pelo programa; falha de rede ou arquivo ruim vira mensagem, sem perder o desenho.
- Malha acima de 50 mil triângulos recebe aviso; acima de 200 mil é recusada.
- STL e OBJ não têm unidade: o cadastro pergunta e mostra as dimensões resultantes antes de gravar.
- Manual ganha um capítulo; versão 1.1.0 e novo instalador. Projetos da 1.0.0 continuam abrindo.
- Antes de mexer, cópia do código 1.0.0.

## Fora desta versão
Peças de 3 ou mais vias (tês especiais); redimensionamento paramétrico (outro DN é outro item; há «duplicar»);
importação SKP, Revit e AutoCAD 3D; conversão em lote; compartilhar a biblioteca pela rede (a pasta pode ser copiada).

## Conferência
Um teste por parte nova (gravar e reler item; achar centro e direção da face; cortar o tubo com peça própria; abrir
projeto sem a biblioteca; ler um STEP; recusar download inválido), o teste de ponta a ponta ampliado e o autoteste do
empacotado.

## Autorizações necessárias
1. Baixar `gmsh` 4.15.2 do PyPI (42 MB) para o ambiente de compilação; vai dentro do instalador.
2. Baixar, para teste, até 3 modelos da biblioteca do FreeCAD em raw.githubusercontent.com: «Water tank 500L» (STEP,
   34 KB), «DN15 Stamped Flange» (STEP, 87 KB) e «Racor» (STEP, 1,7 MB).
