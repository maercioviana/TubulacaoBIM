# Tubulação Industrial (IngeTrazo)

Reescrita do add-on de Blender "Piping Tools" como extensão do IngeTrazo.

**Instalação:** a pasta já está em `%APPDATA%\IngeTrazo\plugins\tubulacao_industrial`. Reinicie o IngeTrazo:
aparecem a aba lateral **Tubulação**, o menu **Tubulação** e a barra de ícones.

## Uso rápido
1. Aba **Tubulação ▸ Dados** (nada selecionado = padrão das próximas linhas): escolha o **serviço**
   (cor NBR 6493 e material típicos), o **material/norma**, o **DN** e a **série/schedule**.
2. **✎ Traçar no desenho**: clique os pontos nos 3 eixos. `←` trava Y, `→` trava X, `↑` trava Z
   (também `X`/`Y`/`Z`); digite o comprimento (m) + Enter; Enter/duplo-clique/Esc termina; `⌫` desfaz o último ponto.
   Começar sobre outra tubulação cria um **ramal com tê**.
3. Aba **Eixos X Y Z**: trechos exatos ±X ±Y ±Z em mm, sem mouse.
4. Selecione uma linha: o painel vira **EDITANDO** (faixa laranja). Abas **Pontos** (coordenadas) e
   **Componentes** (válvulas gaveta/globo/esfera/retenção/borboleta, juntas flangeadas, reduções, com 📍 para
   escolher a posição clicando no tubo). Clique direito ▸ *Editar linha de tubulação…* abre a mesma janela.
5. **Lista de materiais** (tubos em m, curvas, tês, flanges, juntas, parafusos, válvulas) com CSV.
6. **Tabelas**: navegador de todas as tabelas; *modo edição* altera valores e salva em `tabelas_usuario.json`.

**Convenção visual:** borda/fundo **laranja = editável**; caixa **tracejada cinza = calculado**;
faixa laranja = editando, azul = padrão de novas linhas, cinza = só leitura.

## Tabelas incluídas (mm)
Aço carbono ASME B36.10M / NBR 5590 (NPS 1/8–36, Sch 10…160, STD, XS, XXS) · Inox ASME B36.19M ·
Aço rosqueável/galvanizado NBR 5580 (leve, média, pesada) · PVC soldável NBR 5648 · PVC esgoto NBR 5688 ·
PVC-U SDR (ISO 1452) · CPVC NBR 15884 · PEAD NBR 15561/14462 (SDR 41…7,4) · PP-R NBR 15813 · Cobre NBR 13206 (E/A/I) ·
Ferro fundido esgoto NBR 8161 · Ferro dúctil K7/K9 NBR 7675 · Flanges ASME B16.5 (150, 300, 600, 900*, 1500*) e PN 10/16/40 ·
Conexões B16.9 (curva, tê, redução, tampão) · Válvulas B16.10 face a face · 20 serviços/classes de utilização.

## Limites (leia antes de usar em projeto)
- Tabelas são **de referência**, parte de memória das normas; itens "aprox." são estimativas.
  Confira com a norma e o catálogo do fabricante antes de fabricar.
- Não calcula pressão/perda de carga/flexibilidade, nem gera isométricos/spools (use as lâminas do IngeTrazo).
- Ramal: o tê pertence à linha-tronco; se mover a tronco, ajuste o ramal manualmente.
- Conexões de materiais não-aço (PVC, PEAD, cobre…) são genéricas, calculadas pelo diâmetro externo.

## Aba Visual (novo)
Biblioteca de 24 componentes com miniaturas 3D reais no DN/série/classe da linha: tubo, curvas 90 longa/curta e 45, tê reto/redução, reduções concêntrica/excêntrica, tampão, flange, junta flangeada e 5 tipos de válvula. Clique para ver a vista giratória (arraste), as medidas da tabela e inserir na linha selecionada (posição por números ou 📍 no desenho). Itens que não existem no material (ex.: flange em PVC) ficam desabilitados.

## Inserir peça (novo)
Botão **➕ INSERIR PEÇA…** (painel, barra, menu e clique direito) abre a paleta. Escolha a peça e passe o mouse sobre a
tubulação: aparece a peça *fantasma*, alinhada ao **eixo do tubo** (horizontal, vertical ou inclinado), já descontando
o tubo, as curvas das pontas e os flanges. Clique insere; Esc sai. Teclas: **R** gira 90° (volante/atuador/derivação),
**F** inverte o sentido do fluxo, **T** flangeada/solda; digite uma distância (m) a partir do nó mais próximo.
- Válvulas gaveta/globo/esfera/retenção/borboleta, **filtro Y** (cesta para baixo), **junta de expansão**, **medidor de vazão**.
- Reduções concêntrica/excêntrica (lado reto para cima), **tê** (derivação para o lado do mouse; depois trace o ramal a partir da saída do tê), flange e tampão nas pontas.
- **Suportes**: sapata, guia, ancoragem, pendural e abraçadeira; **⛯ Auto-suportes** espaça pelo vão máximo de referência.
- **✔ Verificar o desenho**: interferências entre linhas, vãos sem suporte, gaveta com volante para baixo, retenção em fluxo vertical descendente, filtro mal orientado, trechos curtos e pontas abertas.
- Setas amarelas de fluxo nas peças e setas no desenho; vistas rápidas **Iso / Planta / Frente / Lado**.
Vãos de suporte, comprimentos de filtro/fole/medidor e regras de orientação são de REFERÊNCIA: confira com o fabricante e a norma.

## Manual
manual/Manual_Tubulacao_Industrial.pdf (e .html autônomo): manual ilustrado passo a passo.

## Instrumentos de medição (novo)
**📡 INSERIR INSTRUMENTO…** (painel, barra, menu, clique direito): 15 instrumentos em 3D — vazão (eletromagnético, Coriolis, turbina, vortex, Venturi, placa de orifício + FT, rotâmetro, visor), pressão (manômetro, transmissor, diferencial, pressostato), temperatura (termômetro, transmissor) e análise (pH/condutividade). Em linha (cortam o tubo, com flanges) ou em tomada (niple + válvula de bloqueio). Mesma inserção das peças (fantasma, R/F/T, distância do nó), **tag ISA automática** (FT-001…) e balões ISA no desenho.
**📋 Instrumentos**: índice do desenho (CSV) + catálogo de referência. A verificação confere trecho reto a montante/jusante e rotâmetro vertical. Valores típicos de catálogo: confirme com o fabricante.

## Equipamentos (novo)
**🏭 INSERIR EQUIPAMENTO…** (painel, barra, menu, clique direito): lista 3D com 13 equipamentos — vaso vertical, coluna, vaso horizontal, esfera, tanque atmosférico, bomba centrífuga e in-line, compressor de parafuso e alternativo, soprador, trocador casco e tubos e de placas, caldeira — com **bocais flangeados** (N1, N2, M1…). Peça fantasma, R gira, tag automática (V-101, P-101…), vista giratória e parâmetros (D, L, porte, DN e classe dos bocais, rotação, elevação).
**Ligação de tubulação:** com ✎ Traçar, clique na face de um bocal: o DN e o flange da linha acompanham o bocal.
**📋 Equipamentos:** índice (CSV), bocais com a linha ligada e catálogo. Editor com clique direito ▸ Editar equipamento. A verificação lista bocais sem tubulação. Dimensões típicas/esquemáticas: use a folha de dados do fabricante; NR-13 para vasos, caldeiras e trocadores.

## Tags automáticas (novo)
Tudo sai **com tag**: linhas (sigla do serviço: INC-001, AR-001…), válvulas (HV, NRV, STR, EJ), reduções (RD), juntas (JF), tês (TE), instrumentos (ISA: FT, PT, TT…), suportes (AP, GD, AF, PD, AB), equipamentos (V-101, P-101…) e bocais (P-101-N1), além dos componentes automáticos da linha (INC-001-CV01 curva, -FL01 flange, -TB01 tubo…). Numeração única no projeto, criada na inserção por qualquer caminho.
**🏷 Lista de tags** (CSV) · **Completar tags** (cria as faltantes e corrige repetidas, inclusive em desenhos antigos) · a verificação aponta tags faltando/duplicadas · a lista de materiais ganhou a coluna Tags · opções de exibir tags das peças ou de todos os componentes.

## Ângulo livre e fixação dos suportes (novo)
- **Ângulo de rotação** livre (0–359°) para válvulas e conexões (tê, redução excêntrica), instrumentos e suportes: campo na paleta, aba Itens/Visual e teclas `[` `]` (15°), `R` (90°).
- **Apoio, guia e ancoragem**: a perna parte do **piso mais próximo abaixo** (laje, plataforma… modelados no desenho) ou do **nível 0**.
- **Pendural e abraçadeira**: **laje, viga, pilar ou parede mais próxima**. Escolha em “Fixação dos suportes” (automático, piso, nível 0, laje/viga, parede/pilar, manual) ou na ferramenta com `S` (modo) e `N` (próximo candidato). Auto-suportes usam o mesmo critério.

## Mover / girar o grupo (novo)
Ao **mover ou girar** uma linha ou um equipamento (qualquer eixo), tudo acompanha: pontos, peças, instrumentos, suportes, bocais, tags, balões ISA, etiquetas e setas de fluxo; Aplicar/Editar/listas/verificação passam a usar a posição nova e Ctrl+Z devolve os dados. Implementação: 3 vértices de referência gravados em cada grupo; a transformação rígida atual é calculada a cada leitura. Limites: malha editada à mão ou escala irregular (deixa de acompanhar); equipamentos guardam só a rotação em Z; linhas ligadas não são arrastadas junto (selecione-as juntas).

## Encaixe de equipamentos e instrumentos (novo)
- **Equipamento perto da ponta de uma linha**: gira (yaw), alinha o bocal com o último trecho, encosta o flange e liga; diâmetro do bocal ajustado ao da linha; se o alinhamento exato for impossível, acrescenta perna de ajuste no terminal da linha. Um único passo de desfazer. Teclas: `N` troca o bocal, `E` liga/desliga o encaixe. Código: `encaixe.py`.
- **Instrumento/válvula em trecho curto**: o trecho é alongado (lado livre da linha) em vez de recusar a inserção.
- **Equipamento em série em qualquer trecho reto (qualquer eixo)**: a linha é cortada; entrada alinhada ao eixo, saída religada ao eixo com trechos de ajuste (inclusive degrau em U); peças a jusante seguem para a linha nova (tag nova). `N` troca o par de bocais, `E` desliga. Um passo de desfazer.
- **Base de equipamentos/bombas**: pedestal até o piso mais próximo abaixo ou o nível 0 (mesmo princípio dos suportes de piso). Recalculado ao inserir/aplicar; `B` liga/desliga na inserção.

## Pranchas (novo)
- Botão **🖨 PRANCHAS…**: cria folhas A0–A5, ANSI A–E, ARCH D/E, alongadas ou personalizadas, com várias vistas (planta, frentes, laterais, isométricos) em **janelas virtuais** (contorno não impresso por padrão), escala automática/igual/fixa, tags nas vistas e **Exportar PDF**.
- **Carimbo** padrão com campos editáveis e salvos, ou **importado de DXF/DWG** (qualquer tamanho; LibreDWG do IngeTrazo, ODA ou DXF irmão) com marcadores `{CAMPO}` preenchidos. Reorganizar vistas, trocar o carimbo de folha existente. Código: `pranchas.py`, `dialogo_pranchas.py`.

## Fluxograma esquemático (novo)
- Botão **🗺 FLUXOGRAMA ESQUEMÁTICO…**: gera do desenho 3D uma prancha do compositor (ou DXF) com equipamentos (símbolos), linhas no sentido do fluxo coloridas por serviço, tês/ramais, válvulas, reduções, balões ISA, legenda e carimbo. Layout em camadas, formato automático A4–A0. Código: `fluxograma.py`, `dialogo_fluxograma.py`.

## Engenharia da linha (novo)
Botão **⚙ Engenharia da linha…** (barra, menu **Tubulação**, clique direito na linha):
- Dados de projeto: material (A106-B, A53-B, ERW, A333-6, TP304/316), P, T, sobreespessura, fluido/vazão, isolamento.
- **Memória de cálculo**: espessura ASME B31.3 e schedule mínimo, pressão máxima, teste hidrostático, classe de flange (B16.5 P×T),
  hidráulica (Darcy-Weisbach, K de Crane), pesos e pintura, flexibilidade simplificada (Kellogg). **Aplicar série calculada** e TXT.
- **Spools, soldas e cortes**: limite de comprimento do spool, soldas de oficina/campo, lista de cortes com abertura de raiz e sobremetal de campo.
- **Exportar PCF (Isogen)…**: pela janela da linha ou pelo menu (todas as linhas ou as selecionadas).
- A lista de materiais traz o material por componente (A234, A105, A216, A193/A194…); a **verificação** aponta espessura/classe insuficientes,
  velocidade fora da faixa, flexibilidade e peças de tubo curtas (mínimo = maior entre 50 mm e 3 × espessura).
- Código: `engenharia.py` (comum ao add-on do Blender), `calc_eng.py`, `pcf.py`, `dialogo_eng.py`; teste sem Qt: `python -m tubulacao_industrial.teste_engenharia`.
- Valores de REFERÊNCIA: confirme tensões admissíveis e classes na norma. Flexibilidade só entre dois ancoramentos; senão use CAESAR II/AutoPIPE.

## Editor do projeto (todos os parâmetros, depois do lançamento)
Menu **Tubulação ▸ Editor do projeto…**, botão **✎ EDITOR DO PROJETO** do painel, ou clique direito em uma linha/equipamento.
- **Árvore** com todas as linhas (e, dentro delas, peças, instrumentos e suportes) e todos os equipamentos; filtro por tag; acompanha a seleção do desenho.
- **Linha**: tag, serviço, material, DN, série, flange, extremidades, raio, **projeto e engenharia** (material de cálculo, pressão, temperatura,
  sobreespessura, vazão, ρ, μ, isolamento, spool máximo, abertura de raiz, sobremetal) e **pontos** (editar coordenadas, inserir e remover vértices;
  peças e derivações são reposicionadas).
- **Peça / instrumento / suporte**: trocar o **tipo**, tag, trecho, posição (ou escolher no desenho), extremidades, giro, sentido, redução, altura do
  suporte e **folha de dados** (fluido, faixa mín./máx., unidade, ponto de ajuste, observações).
- **Equipamento**: tag, **tipo**, D, L, porte, posição X/Y/Z, giro, DN/classe padrão, **DN, classe e projeção de cada bocal** e dados de processo
  (fluido, P e T de projeto, material, observações). Mover/girar leva junto as linhas ligadas aos bocais (opção).
- Cada «Aplicar» é um passo de desfazer (Ctrl+Z).

### Seccionar e remover trechos (Editor do projeto ▸ linha ▸ aba Pontos)
- **✂ Seccionar a linha**: escolha um ponto intermediário (ou informe uma distância depois do ponto selecionado). O 1º pedaço mantém a tag; o 2º
  vira uma nova linha (tag automática ou a que você digitar), com as mesmas propriedades. Peças, instrumentos, suportes e derivações vão para o
  pedaço onde estão. As extremidades criadas nos cortes podem ser livres, flangeadas ou com tampão.
- **🗑 Remover trecho(s)**: selecione uma linha da tabela (remove o trecho que sai dela) ou várias (remove todos os trechos entre a primeira e a
  última). O que sobra vira uma linha (corte na ponta) ou duas (corte no meio). Peças e derivações sobre o trecho removido saem junto, com aviso.
- Tudo é um passo de desfazer (Ctrl+Z).
- **✂ Cortar o trecho em partes e suprimir…** (aba Pontos): selecione o ponto onde começa o trecho, informe um ou mais **pontos de corte** (mm desde o
  início do trecho; há atalhos «em 2/3/4 iguais») e marque as partes a **suprimir**. As partes mantidas que ficarem separadas viram linhas
  distintas (a primeira mantém a tag); peças e derivações das partes suprimidas saem, com aviso.
- **✂ Cortar e suprimir trecho (marcar no desenho)** — menu Tubulação, clique direito na linha, ou botão na aba Pontos do editor. Clique um ponto da
  tubulação e depois outro: o trecho entre os dois fica marcado (traços de corte e cruzes). Pode marcar vários trechos antes de aplicar.
  **Enter** aplica · **⌫** desfaz a última marca · **F** troca as extremidades criadas (livre/flange/tampão) · **Esc** cancela. Os pontos
  encaixam nos vértices; os dois cliques devem estar na mesma linha. Um passo de desfazer.

## Catálogo visual e consistência de juntas (inspirado no AVEVA E3D)
- **📚 Catálogo visual**: especificação + DN + flange filtram os componentes; árvore por categoria com GTYPE e miniaturas, busca, vista 3D
  com P-points (P1 chegada, P2 saída, P3 derivação/bocais), eixo, DN, extremidade, norma e medidas. Código: `catalogo.py`.
- **Verificar o desenho** agora checa juntas, ângulos, declividade, bocais, derivações e transições (diâmetro, classe, material);
  itens com 🔧 têm **Aplicar solução** (um passo de desfazer). Código: `juncoes.py`; teste: `python -X utf8 -m tubulacao_industrial.teste_juncoes`.
- Normas e limites de confirmação: ver `INSPIRACAO_E3D.md`.

## Isométrico automático
Botão **📐 ISOMÉTRICO** (ou menu Tubulação ▸ Isométrico (folhas) / (exportar DXF)): usa as linhas selecionadas ou todas; **uma folha A3 por
linha** com eixo isométrico (norte = +Y), cotas centro a centro, coordenadas e ligação das pontas, válvulas, flanges, reduções, tês, suportes,
instrumentos, soldas numeradas (oficina/campo), lista de materiais, lista de cortes e o carimbo salvo em Pranchas. Sem escala.
Limites: não detecta cruzamentos na projeção; linhas muito longas devem ser seccionadas; um isométrico novo não substitui o anterior.
Código: `isometrico.py`; teste: `python -X utf8 -m tubulacao_industrial.teste_isometrico`.

## Aba «📏 Spools» (ajuste de dimensão)
Selecione uma linha ▸ aba **Spools**: escolha o spool, digite o novo comprimento (ou use ±1/10/100), o tubo reto que absorve a diferença e o lado
que se desloca; **Aplicar** é um passo de desfazer. Peças e derivações acompanham; recusa tubo abaixo do mínimo, spool acima do máximo da linha e
ponta presa a bocal. Código: `spool.py`, `aba_spool.py`; teste: `python -X utf8 -m tubulacao_industrial.teste_spool`.

## Simulação hidráulica (fase 1)
Botão **💧 SIMULAÇÃO HIDRÁULICA** (ou menu Tubulação): rede de líquido em regime permanente montada do desenho. Informe bombas (ligada, vazão e
altura nominais), vasos/tanques (nível e pressão), pontas livres (pressão ou fechada) e abertura das válvulas; resultados por trecho, bombas
(com NPSH disponível), leituras de manômetros/medidores e avisos. Dados salvos em `simulacao.json`.
Simplificações: curva da bomba parabólica (H0 = 1,25·Hn); válvula parcial com K proporcional a 1/abertura²; trocador com K fixo; bocal acima do
nível do tanque fica fechado; gás, vapor, compressores e transientes não são simulados. Código: `rede.py`, `dialogo_sim.py`;
teste: `python -X utf8 -m tubulacao_industrial.teste_rede`.

## Simulação — operação ao vivo no 3D (fase 2)
Com a janela de simulação aberta, o modelo mostra cada trecho colorido pela velocidade (cinza sem fluxo, azul < 1, verde até 3, vermelho > 3 m/s),
seta no sentido real do fluxo, vazão, pressões nas pontas, abertura das válvulas, estado das bombas e leituras dos instrumentos. Com «Operação ao
vivo», ligar/desligar bomba ou mudar abertura/pressão recalcula sozinho. Fechar a janela limpa o 3D. Se o desenho mudar, simule de novo.

## Simulação no tempo (fase 3)
Na janela de simulação, **⏱ SIMULAÇÃO NO TEMPO**: duração e passo; **alarmes** de nível (muito baixo/baixo/alto/muito alto); **comandos**
(bomba liga/desliga por nível; controle PI de válvula); **gráfico** de níveis, vazões e aberturas, **lista de eventos** e **linha do tempo** que
mostra cada instante no 3D. Quase-estática: sem inércia, golpe de aríete ou temperatura; vaso horizontal e esfera usam área média.
Correção: bocal acima do nível agora recebe líquido (descarga livre) e não fornece. Código: `dinamica.py`, `dialogo_din.py`;
teste: `python -X utf8 -m tubulacao_industrial.teste_dinamica`.

## Listas de projeto, pesos e CG
Botão **📋 LISTAS DE PROJETO**: linhas (com comprimento, peso vazio/cheio, centro de gravidade e ligações), válvulas, soldas, suportes (com carga
estimada pelo vão), bocais e spools; **Exportar CSV** no formato do Excel em português. Peso só de tubo e conexões soldadas. Código: `listas.py`.

## Interferências com equipamentos e construção
«Verificar o desenho» acusa tubo que invade equipamento ou grupo modelado (laje, viga, parede) ou fica a menos de 25 mm dele (mais o isolamento).
Aberturas em faces não são consideradas. Código: `interferencias.py`; teste: `python -X utf8 -m tubulacao_industrial.teste_listas`.

## Adaptação automática de diâmetros e ligações
Sempre que uma linha é criada ou alterada: bocal, outra linha ou tronco de diâmetro diferente recebem **redução** (excêntrica na horizontal; face plana em cima na sucção de bomba), em série se o salto passar de 2:1; no bocal entra **flange** na classe do equipamento, e material
diferente ganha **junta de transição**. A linha mantém o diâmetro escolhido; as peças automáticas são refeitas a cada mudança e saem quando a
ligação deixa de existir. O equipamento não é mais modificado no encaixe. Válvula ou instrumento em linha com **diâmetro próprio** (paleta ▸
«Diâmetro da peça») ganha redução antes e depois. Depois de mover equipamentos, use **🔩 Adaptar diâmetros e ligações**. Trecho curto demais
gera aviso. Código: `adaptar.py`; teste: `python -X utf8 -m tubulacao_industrial.teste_adaptar`.

## Nivelamento automático das ligações
Depois de qualquer criação, edição ou movimento, sem clicar em nada: o bocal é nivelado com o trecho que chega **ajustando a altura do
equipamento** (o pedestal vai até o piso). Se o equipamento teria de entrar no piso, ou se há ligações em cotas diferentes, a linha ganha um
**desvio em Z** junto ao bocal (curvas de 90°, ou de 45° em desníveis pequenos). Diâmetros e flanges são adaptados em seguida. Ctrl+Z desfaz o
ajuste (que não é reaplicado no mesmo estado); abrir um arquivo não o altera. Desligue na caixa do painel; **Nivelar e adaptar o desenho todo**
trata o que já estava desenhado. Alcance: ponta a até 30 cm do bocal em planta. Código: `nivelar.py`, `automatico.py`; teste:
`python -X utf8 -m tubulacao_industrial.teste_nivelar`.

Eixos: se um trecho vertical puder absorver a diferença, a cota da tubulação é ajustada sem criar curvas. Eixo fora em planta ou
falta de reta junto ao bocal: o equipamento é alinhado/afastado o necessário. Na redução excêntrica o flange fica no eixo do
bocal e a cota do restante do tubo se desloca (metade da diferença de diâmetros) até um trecho vertical ou ponta livre; sem isso,
ela é desenhada concêntrica, com aviso.
