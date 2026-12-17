# Inverter o fluxo de uma linha (1.2.0)

## Pedido e escolha
Editar o sentido do fluxo independentemente da ordem em que a linha foi desenhada ou conectada.
Opções: **A. marca por linha (escolhida)**; B. sentido por trecho entre tês (mais telas e sentidos incoerentes no tê);
C. reescrever os pontos ao contrário (quebra ramais, presos pelo ponto inicial, e troca as reduções de lado).

## Desenho
- Campo `fluxo_inv` na linha (falta = False; projetos antigos abrem iguais). Geometria e conexões não mudam.
- Botão «Inverter fluxo» no editor da linha; entra no desfazer.
- A peça continua com o próprio `inv`, relativo ao fluxo da linha.
- Seguem o fluxo: setas 3D, corpo do filtro Y e peças próprias, retenção e rotâmetro, trechos retos, declividade (e a
  correção automática, que então sobe o lado a montante), fluxograma, simulação, cálculo (desnível), listas (Início/Fim),
  PCF (ordem das pontas da válvula) e inserção de equipamento em série.
- `nivelar._inverter` (mesma linha escrita ao contrário) troca a marca, para o fluxo físico não mudar.

## Limite
Equipamento inserido em série numa linha invertida que seja ramal ou tenha redução: mantém a lógica pela ordem dos pontos
e avisa para conferir os bocais.

## Prova
`plugins/tubulacao_industrial/teste_sentido.py`, demais `teste_*.py`, `tests_tubulacaobim`.
