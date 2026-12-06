# Forma3D 0.5 experimental
Qwen3.5 9B Q4, leitura de cotas e vistas em etapa separada, OCR local em português e inglês, revisão de modelos complexos, validação geométrica e alertas de interferência. Confira as medidas antes da exportação.
Instalador completo: extraia todos os arquivos juntos; execute Forma3D_Offline.exe com todos os BIN ao lado. IA e OCR incluídos, sem downloads durante uso. Instala separado da 0.4. Portátil não inclui dados OCR; usa visão e texto PDF, após preparação com internet.
Windows x64, 16 GB RAM como alvo experimental; consumo e desempenho ainda não medidos. CPU, contexto 8192, um modelo de cada vez.
Limites: caixas alinhadas e cilindros verticais; sem biblioteca de ferragens, recortes, furos, inclinações e perfis vazados. OCR e revisão não garantem precisão. SKP/DXF editáveis, não projeto executivo certificado. Comparação com desenhos de Rondonópolis pendente.
Desenvolvimento: Python 3.12, pip install -r requirements.txt openskp==1.8.0; python -m unittest -v test_engine. Modelo qwen3.5:9b-q4_K_M. Build inclui tessdata_fast 4.1.0 e teste de OCR e inferência. Binários sem assinatura digital.

## Mesa redonda com pedestal central
O caminho rápido usa texto de um PDF cotado ou OCR de uma imagem nítida.
Informe o título e as seis cotas explícitas, com unidade, como no exemplo:
```
Mesa redonda com pedestal central
Diâmetro do tampo: 110 cm
Altura total: 75 cm
Espessura do tampo: 30 mm
Diâmetro do pedestal: 120 mm
Diâmetro da base: 70 cm
Espessura da base: 25 mm
```
A prévia gera tampo, pedestal e base circular separados. Não calcula fixações
ou estabilidade. Pedestal cônico, tampos ovais ou formas livres não usam esse atalho.

Se as cotas não estiverem legíveis na imagem, abra **Mesa redonda por medidas**
na tela inicial. Preencha as seis cotas para gerar, salvar e reabrir a prévia
sem IA. Além do SKP e do PDF, a prévia pode ser exportada como DXF de revisão
em milímetros, com um grupo de faces por peça (não é um DWG nem lista de corte).

Com o modo offline já preparado, **Gerar ao importar** inicia a análise logo
após abrir a referência. Desmarque se precisar anexar outras vistas antes de
processar. A mesa redonda reconhecida pede apenas as cotas que faltam ou
discordam. Se a altura do pedestal, a espessura da base e a do tampo estiverem
cotadas, a altura total é calculada localmente.

Se já houver uma exportação com o mesmo nome, os próximos arquivos recebem
um sufixo de sequência (por exemplo, `Forma3D_PREVIA_02.skp`). O app mostra
os nomes realmente gravados ao final e não sobrescreve as versões anteriores.

Em fichas técnicas de armários, registrar que existe painel traseiro ou que
há prateleiras não implica saber suas medidas e posições. Se a ficha confirmar
a traseira mas não indicar sua espessura, a prévia pedirá somente essa medida.
Prateleiras sem medidas continuam fora da geometria de revisão.

Se o catálogo informar apenas o diâmetro e a altura de uma mesa redonda, o
volume circular pode ser exibido como referência, sem exportação de peças.
Uma vista cotada do pedestal e da base permite tentar o detalhamento.
