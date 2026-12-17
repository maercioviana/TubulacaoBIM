# TubulaçãoBIM

Programa livre para projetar tubulação industrial e instalações hidráulicas residenciais em 3D, em português, para Windows.

Versão atual: 1.4.0. Leia os [limites conhecidos](#limites-conhecidos) antes de usar em projeto real.

![Projeto residencial: banheiro e cozinha com água fria, água quente e esgoto](docs/tubulacaobim/imagens/residencial.png)

## O que ele faz

Ao abrir, você escolhe a modalidade. Cada uma tem a sua faixa de comandos, os seus materiais e a sua biblioteca.

**Residencial**
- Água fria em PVC soldável marrom (20 a 60 mm), conexões azuis de solda e rosca e PVC roscável branco.
- Água quente em CPVC, PP-R e cobre.
- Esgoto e ventilação de DN 40 a 200, com joelhos, junções, tês, reduções e luvas, e declive conferido pela NBR 8160.
- Bacia sanitária com válvula de descarga, lavatório e pia de cozinha com torneira, válvula e sifão, e caixas sifonada, de gordura e de inspeção, com os bocais de água e esgoto.
- Um assistente em janela flutuante conduz o projeto passo a passo e mostra o que vem antes e depois de cada etapa. Liga e desliga em Início › Assistente.

**Industrial**
- Traçado em 3D com aço, flanges, válvulas, instrumentos, suportes e equipamentos.
- Verificação, cálculos de engenharia e simulação hidráulica.
- Isométricos, fluxograma, listas de materiais e pesos, e pranchas em PDF.

**Nas duas**
- Lista de materiais tirada do desenho, com as tags de cada linha.
- Biblioteca própria: guarde peças e equipamentos desenhados ou importados (STEP, STL, OBJ, glTF, COLLADA).
- Troca com a suíte: arquitetura do [ArchBIM](https://github.com/maercioviana/ArchBIM), elétrica do [EletricaBIM](https://github.com/maercioviana/EletricaBIM), estrutura do EstrutCALC e interferências no ClashBIM, pela pasta de troca `Documentos\ArchBIM\Troca` ou direto com o ArchBIM aberto.

| Louças e caixas | Assistente | Industrial |
| --- | --- | --- |
| ![Bacia, lavatório, pia e caixas](docs/tubulacaobim/imagens/loucas-e-caixas.png) | ![Assistente passo a passo](docs/tubulacaobim/imagens/assistente.png) | ![Projeto industrial com bomba e tanque](docs/tubulacaobim/imagens/industrial.png) |

## Instalar

Baixe o instalador na página de [versões](../../releases/latest) e execute. Ele instala por usuário, sem senha de administrador, e não é preciso ter Python. O manual em PDF está na mesma página e também vai junto na instalação.

O instalador não tem assinatura digital, então o Windows pode mostrar um aviso. Confira se o arquivo veio desta página antes de escolher "Mais informações" e "Executar assim mesmo".

Para rodar pelo código-fonte, com Python 3.13:

```powershell
python -m venv .venv
.venv\Scripts\python.exe -m pip install -r requirements.txt -r requirements-delivery.txt
.venv\Scripts\python.exe main.py
```

## Limites conhecidos

- Residencial: as peças têm medidas médias de catálogo (confira o fabricante). Louças e caixas têm modelo único, só com escala e tamanho. Não há dimensionamento de vazão por pesos (NBR 5626) nem por UHC (NBR 8160).
- No IFC, linhas e equipamentos saem como IfcBuildingElementProxy. IFC de fora não se importa; use .igz ou .ecalc.
- A conversa direta com o ArchBIM pede a «Ponte de IA (MCP)» ligada nele.
- Fluxo: um sentido por linha.
- Não importa SketchUp (.skp).
- Tabelas e cálculos são valores de referência. Confira com a norma vigente e o fabricante. Regras de normas Petrobras (N-76, N-57, N-58, N-59) não foram confirmadas.

## Origem e licença

O TubulaçãoBIM é uma versão modificada do [IngeTrazo](https://github.com/ingelibre/ingetrazo) 0.6.4.2, © 2026 Marco Sumari Tellez e colaboradores (veja [AUTHORS](AUTHORS)). O código próprio do TubulaçãoBIM está nas pastas [`tubulacaobim`](tubulacaobim) e [`plugins/tubulacao_industrial`](plugins/tubulacao_industrial). O README original está em [README.ingetrazo.md](README.ingetrazo.md).

Licença [GPL-3.0-or-later](LICENSE), sem qualquer garantia. Você pode usar, estudar, modificar e redistribuir o programa nos termos dessa licença.

Achou um erro? Abra uma [issue](../../issues) com a versão do programa e os passos para repetir o problema.
