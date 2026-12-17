# AVEVA E3D / PDMS como inspiração — o que foi adotado e o que falta confirmar

Pesquisa feita em 03/12/2026.

## Como o E3D organiza peças
| Conceito E3D | O que é | No plugin |
|---|---|---|
| SPEC → SPCOM → SCOM | a especificação aponta (CATREF) para o componente do catálogo | seletor Especificação + DN + Flange no **Catálogo visual**; só aparece o que se aplica |
| GTYPE | tipo genérico (usado na verificação de consistência do ramal) | coluna GTYPE (TUBI, ELBO, TEE, REDU, CAP, FLAN, GASK, VALV, FILT, INST, ATTA, EQUI) |
| PTSET / P-points | posição, direção, tipo de ligação e diâmetro de cada ponto; chegada e saída numeradas | tabela P1/P2/P3 e setas na vista 3D (`catalogo.p_pontos`) |
| GMSET | geometria 3D do componente | vista 3D giratória e miniaturas |
| COCO | compatibilidade entre tipos de ligação | `juncoes.py`: material, classe, face/furação, diâmetro, espessura |
| BRAN head/tail, data consistency | ramal do bocal ao bocal, verificação de consistência | `juncoes.verificar` na janela **Verificar o desenho**, com **Aplicar solução** |

Fontes (manuais AVEVA):
- https://help.aveva.com/AVEVA_Everything3D/2.1/CSRM/CSRM10.11.01.html
- https://help.aveva.com/AVEVA_Everything3D/1.1/CSRM/CSRM4.05.07.html
- https://help.aveva.com/AVEVA_Everything3D/2.1/DRMPGC/DRMPCM24.09.15.html

## Soluções de transição aplicadas
| Situação na união / bocal | Solução |
|---|---|
| diâmetros diferentes | redução: excêntrica na horizontal (face plana em cima na sucção de bomba, em baixo nas demais), concêntrica na vertical |
| classe de flange diferente (mesma furação) | linha de classe menor sobe para a maior |
| ASME x PN | aviso: solução manual |
| aço x inox, aço x cobre | kit de junta isolante (item na lista de materiais, anel laranja no modelo) |
| metal x plástico | adaptador / flange de transição no lado metálico flangeável |
| nenhum lado flangeável | aviso: solução manual |
| espessuras diferentes (aço, mesmo DN) | aviso: bisel interno |
| pontas desalinhadas (até 60 mm) / bocal | levar a ponta ao ponto |
| esgoto, pluvial, vapor, condensado, ar | declividade mínima aplicada no sentido do fluxo |
| 90° horizontal em esgoto/pluvial | duas curvas de 45° |

## Normas — grau de confirmação
- **NBR 8160**: 2 % até DN 75 e 1 % a partir de DN 100; peças até 45° em trechos horizontais — confirmado só em fontes
  secundárias (apostilas); confira o texto oficial.
- **NBR 10844** (pluvial 0,5 %), declividades de vapor/condensado/ar: de memória / prática de projeto, **não pesquisadas**.
- **PETROBRAS N-115** (fabricação e montagem): só o sumário de uma cópia pública foi visto (suportes → N-1758;
  peças de espaçamento entre flanges → N-120).
- **N-76** (materiais de tubulação), **N-57**, **N-58**, **N-59**: conteúdo **não confirmado**; nenhuma regra do plugin é
  atribuída a elas como verificada. Para certificar o projeto, as classes de tubulação da N-76 precisam ser carregadas a
  partir da norma que você tem licença de usar (`tabelas_usuario.json`).
- ASME B16.5 / B16.9 / B16.25 / B31.3 e códigos API nas fichas: referência de memória.

## Ainda não coberto (inspirado no E3D)
Classes de tubulação por serviço (SPEC fechada com seleção obrigatória), tabela COCO editável, quebra de classe dentro de
uma mesma linha, roteamento automático e isométrico por ramal (já há exportação PCF).
