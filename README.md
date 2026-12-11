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

## Reusar um pacote de IA local no Windows (teste)
Se você já tem um pacote completo e confiável, a candidata pode usar sua
pasta sem copiar ou baixar o modelo. A raiz precisa conter
`ai\ollama.exe` e `models`, com `qwen3.5:9b-q4_K_M` já instalado.
Use um caminho absoluto local a partir do PowerShell:

```powershell
$env:FORMA3D_LOCAL_AI_ROOT = 'C:\caminho\Forma3D-com-IA'
& 'C:\caminho\candidata\Forma3D.exe'
Remove-Item Env:FORMA3D_LOCAL_AI_ROOT
```

A configuração vale para essa sessão. Não altera a instalação estável.
Se a raiz explícita contiver a pasta opcional `ollama-local`, só o
processo Ollama usa essa pasta como perfil. Não altere `USERPROFILE`
ao abrir o Forma3D; ele precisa do perfil normal para escolher arquivos.
Se o pacote estiver incompleto, a candidata avisa e não tenta baixar outra
cópia. Não aponta para um serviço remoto e não muda o modelo padrão.

Na verificação do instalador, `offline_ai_probe.py --port 11435` envia um
desenho fictício ao Ollama no próprio computador, confere as duas cotas
e exige evidência de geração de tokens. É um teste do motor visual, não
uma prova de montagem ou exportação de um móvel. A porta deve corresponder
à instância local já iniciada com o modo nuvem desativado.

## Modo experimental de revisão de painel com IA leve
A opção `FORMA3D_LIGHT_PANEL=1` usa somente o modelo **qwen3.5:0.8b** já
preparado no pacote local. Defina também `FORMA3D_LOCAL_AI_ROOT` se o
pacote estiver em outra pasta. O modo não procura por servidor externo,
não instala modelos e não recorre ao 9B em silêncio. Sem essa opção,
o comportamento padrão continua o mesmo.

Este piloto aceita uma única imagem legível, identificada como chapa
retangular com vistas frontal e superior. No desenho de teste, os rótulos
são `CHAPA RETANGULAR ÚNICA`, `VISTA FRONTAL` e `VISTA SUPERIOR`.
Serve para uma chapa sem
recortes, furos, ferragens ou vários módulos. A IA sugere largura, altura
e espessura; as caixas do formulário ficam vazias. Confira as três cotas
no desenho antes de digitá-las. O app bloqueia a exportação até que elas
sejam informadas na mesma referência e recusa cotas explicitamente
conflitantes quando consegue lê-las. A ausência de aviso não prova que
o desenho está livre de conflitos. A saída permitida é prévia de
revisão, nunca arquivo executivo. Os atalhos sem IA continuam disponíveis.

## Estante de compensado com espaçadores: revisão a partir do PDF
Neste formato de plano, o Forma3D cruza as instruções de corte, a folha
de aproveitamento, as cotas de furação e a sequência da montagem. O OCR
em inglês é local e confirma no desenho a posição do fundo. As quatro
seções precisam fechar; a alternativa em madeira maciça não é usada
como fonte de medidas. Se faltar uma cota ou a posição do fundo não
for legível, o aplicativo mostra a pendência e não gera um modelo.

Apenas **Salvar estante para revisão (.skp)** permite salvar as duas
laterais, as três prateleiras e o fundo. As peças são volumes nominais
sem arredondamentos, usinagem, ferragens ou furos. Não é um projeto
executivo nem um fluxo para qualquer PDF de estante.

## Candidata Windows para teste separado
Extraia a pasta completa do artefato de teste. Mantenha os arquivos
`Forma3D.exe`, `_internal` (pasta) e `tessdata` juntos. Ele inclui OCR em
português e inglês, **mas não inclui o Ollama nem os pesos Qwen**. Para
testar IA sem internet, aponte para um pacote local já preparado, como
explicado acima. Teste esta candidata separada da versão estável. O
`SHA256SUMS.txt` registra a assinatura SHA-256 de cada arquivo para
verificar a integridade da cópia.

## Listas de corte nativas em polegadas
Quando o PDF tem uma lista numerada e colunas explícitas
`T × W × L`, o Forma3D pode conferir a quantidade e o tamanho de
cada chapa sem carregar o Qwen. Mostra página, seção e dimensões em
milímetros, na ordem espessura × largura × comprimento da própria lista.
A numeração pode recomeçar em outra seção; por exemplo, caixa e porta.
Uma continuação tem de estar na página seguinte, na mesma seção e com
a próxima numeração. Ferragens identificadas são separadas das chapas.

Uma medida faltante, sem unidade ou tipograficamente ambígua não vira
uma medida confirmada. O leitor não mede fotos pela escala e não
converte dimensões de chapa em posições de montagem. Se a prateleira
for ajustável, a revisão pede a altura escolhida da face inferior a
partir da base externa. Nenhum SKP técnico é liberado só pela lista.

## Armário reto com tabela de coordenadas
Há uma rota de revisão offline para um PDF nativo com três páginas: uma
para **Frente** (X/Z), uma para **Planta** (X/Y) e uma para **Corte** (Y/Z).
Identifique a página, por exemplo, como `ARMÁRIO RETO - FRENTE`. Declare
`Cotas em mm a partir da mesma origem.` nas três páginas. As posições são
os limites cotados de cada peça, não a distância medida no papel.

Use o mesmo código, nome e eixo de espessura para a peça em cada vista.
Exemplo de uma linha em uma frente:

```text
P1 | Prateleira | Z | X 19 : 727 | Z 392 : 408
```

Os limites do eixo repetido precisam coincidir entre as vistas. Um `?`
marca um limite ausente. Se faltar só um limite no eixo de espessura,
a confirmação desse valor pode completar a peça. Se faltar uma posição,
uma vista ou houver conflito ou sobreposição, a montagem não é liberada.
A exportação produz somente volumes retangulares de revisão. Não
representa usinagens, furos, ferragens ou medidas de fabricação. Para
guardar também as páginas que deram as coordenadas e o valor da
espessura que foi digitada, use **Salvar projeto** (JSON).

## Gaveta com rebaixos nos topos e fundo por baixo

Uma lista de corte nativa pode separar face decorativa, frente/traseira da
caixa, laterais e fundo. Quando as quantidades e a identificação das peças
fecham, **Conferir caixa com rebaixos** oferece uma prévia de uma gaveta.
A lista fica disponível mesmo sem IA e não autoriza a montagem por si só.

Confirme os quatro rebaixos passantes por dentro, o fundo aplicado por baixo
e rente às bordas, e informe a profundidade cotada dos rebaixos. A largura
externa vem desse fundo, e o comprimento do rebaixo é conferido contra a
espessura das peças de topo. Só inclua a frente decorativa quando estiver
centralizada e encostada na caixa e souber a sobra abaixo do fundo.

Se o PDF vetorial traz a planta da própria lateral, a identificação da peça
e as duas cotas ligadas ao rebaixo, o app pode sugerir a profundidade e
indicar a página. Confira a sugestão: ela não confirma o encaixe nem a
posição da frente. Sem evidência consistente, o campo continua em branco.

Outros encaixes ou dimensões que não fecham ficam sem montagem. A prévia de
revisão não inclui furação, arredondamentos, corrediças ou corpo do gaveteiro.

## Listas nativas de peças em milímetros

Em tabelas com número, descrição, quantidade e as três dimensões
identificadas em milímetros, o app lista as chapas e indica a página.
Cabeçalhos como M1/M2/M3, sem legenda de ordem e unidade, não são
interpretados por tamanho. Em PDFs longos, a leitura usa só a página
selecionada. A lista, sozinha, não autoriza montagem nem gera SKP.

### Listas métricas com ferragens e variantes

O leitor local de PDF também reconhece listas nativas com unidade em milímetros e cabeçalhos trilingues delimitados, inclusive abreviações de comprimento, largura e espessura. A tabela de chapas precisa ter bordas e legendas compatíveis; palavras soltas, colunas sem legenda ou linhas ilegíveis não viram cotas. Se uma grade vizinha de ferragens dividir a mesma moldura, o app separa as colunas pelas bordas dos cabeçalhos e confere a sequência de itens antes de exibir a lista.

A leitura mantém material quando está impresso. Peças comuns e opções do móvel aparecem em grupos separados, sem somar opções concorrentes nem escolher uma pelo usuário. A lista é um diagnóstico para conferência, não define montagem, não gera SKP e não valida um projeto para fabricação.

### Interferência na posição modelada das portas

Ao abrir um projeto de peças ou tentar exportá-lo, o Forma3D verifica se portas
retangulares identificadas no modelo ocupam volume em comum. Se isso acontecer,
o aviso mostra os pares e a interseção nas três direções; a exportação fica
bloqueada, mas o projeto editável em JSON pode ser salvo para corrigir as
posições. O teste é local e não precisa do motor de IA.

Contato sem volume em comum ou projeções coincidentes em alturas separadas não
disparam esse bloqueio. Ele não comprova folga, ferragens, giro ou a segurança de
geometrias não analisadas. Não muda medidas nem valida fabricação.

### Vistas do mesmo móvel em folhas diferentes

Em PDFs vetoriais compatíveis, o Forma3D liga vista superior, frontal interna
e cortes de folhas vizinhas quando as legendas têm o mesmo código. Se o quadro
da vista frontal estiver bem delimitado, conta os rótulos dessa vista sem
somar os cortes. Se o quadro for ambíguo, deixa a contagem para revisão.
Medidas de cavas de gaveta e porta são lidas das notas com unidade explícita
e exibidas separadas das dimensões dos componentes.

Essa leitura é local e não precisa de IA. É uma conferência do desenho, não
libera geometria técnica ou SKP e não estima posições, espessuras ou folgas.

### Cota pequena de espessura no modo leve

Quando o Qwen não lê a espessura da chapa na imagem inteira, o Forma3D procura
a própria inscrição do painel na imagem original. Se duas leituras locais do
recorte coincidirem, com o rótulo e a unidade escritos na mesma linha, o app
mostra o valor e destaca o trecho. Esse apoio não confirma nem preenche a cota
por você. As três medidas continuam exigindo conferência antes de montar uma
chapa de revisão. Inscrições de outra peça, números soltos ou valores
conflitantes não viram medida.

### Lista de estoque fotografada em polegadas

O Forma3D pode ler listas raster com o título e as colunas impressas de ID,
nome, quantidade, material e dimensões na ordem espessura × largura ×
comprimento. Só mostra as linhas que coincidem em duas leituras locais,
converte as frações para milímetros e mantém chamadas de nota que estiverem
visíveis. Linhas cortadas, colunas incertas, códigos repetidos ou medidas sem
unidade não entram como confirmadas. Isso não é uma montagem nem gera SKP.
Cotas das vistas, desníveis de frente e encaixes devem ser conferidos no
detalhe de cada grupo de gavetas.


Se o OCR normal só conseguir ler parte de um cabeçalho, o Forma3D pode
tentar as duas leituras da tabela sem depender do Qwen. Essa etapa não
dispensa a identificação de quantidade, ordem de colunas e unidade nas
duas leituras. Se nenhuma linha coincidir, o aplicativo orienta a usar
o PDF original ou uma imagem nítida da tabela completa, sem montar peças.


Em algumas listas com códigos por uma letra (A, B, C), o Forma3D separa
a sequência dos códigos de chamadas alfabéticas soltas no desenho. A
ordem das letras precisa ser coerente, sem duplicatas e sem misturar com
IDs alfanuméricos. I e O ficam para conferência manual. As duas leituras checam cabeçalhos, quantidades, unidades
e medidas; letras não lidas nunca são preenchidas pela sequência. A
leitura continua sendo só de estoque para revisão, sem exportação SKP.
Quando há ilustrações à volta, colunas ou faixas de cor podem sugerir
onde fazer o recorte. Nem a cor nem o recorte comprovam nenhum dado.

### Diagnóstico offline sem abrir a interface

No PowerShell, na pasta do Forma3D, use um nome de arquivo novo:

```powershell
$p = Start-Process -FilePath .\Forma3D.exe -ArgumentList '--diagnostico-offline','diagnostico.json' -Wait -PassThru
$p.ExitCode
```

O diagnóstico roda OCR em duas amostras internas, uma por idioma. Verifica a
presença do Ollama e o tamanho dos arquivos que o manifesto do modelo declara.
Usa as mesmas variáveis do app (`FORMA3D_LIGHT_PANEL`, `FORMA3D_LOCAL_AI_ROOT`,
`FORMA3D_TESSDATA`); se usa o atalho com o Qwen leve, aplique a mesma configuração
na sessão antes de executar. Não abre seus documentos, não inicia a IA, não
baixa arquivos, não valida o hash dos pesos e não gera peças.

- **0:** OCR e arquivos locais passaram na checagem preliminar.
- **1:** consulte o novo JSON para saber o que faltou ou falhou.
- **2:** argumentos ou destino inválidos; um arquivo existente não é sobrescrito.
