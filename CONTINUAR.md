# Forma3D: como retomar

**Plano de lançamento e primeiro teste:** [ROTEIRO_FORMA3D.md](ROTEIRO_FORMA3D.md).

Última conferência: 07/12/2026. Este arquivo é o ponto de retomada do projeto. Não depende de uma conversa anterior.

## O aplicativo e seu intuito

**Descrição:** ferramenta de Windows para arquitetos, projetistas de móveis e marceneiros. Recebe uma imagem ou um PDF com as vistas e as cotas de um móvel, interpreta as medidas e monta uma prévia 3D. O objetivo é exportar a estrutura em componentes separados e editáveis no SketchUp (SKP), com DXF como formato complementar; não apenas entregar uma imagem, um bloco único ou uma malha que se pareça com o móvel.

**Problema que resolve:** ao receber um desenho técnico, a pessoa não deveria precisar digitar tudo de novo nem reconstruir manualmente o que já está cotado. Quando o desenho é suficiente, o fluxo desejado é **selecionar a referência → conferir a prévia → abrir o 3D no SketchUp**. Quando falta informação, o Forma3D deve reaproveitar o que já leu, calcular o que puder provar e pedir **só a cota ou a vista que falta**, de preferência marcando a região certa no desenho.

**Princípios do produto:** processamento offline por padrão; rapidez no público-alvo com 16 GB de RAM, hipótese de produto ainda a validar; leitura direta e geometria primeiro, IA local só onde fizer diferença. Cotas confirmadas, deduzidas e estimadas não são a mesma coisa. O app não deve inventar medidas ocultas nem liberar uma prévia incompleta como desenho de fabricação.

**Escopo:** o foco atual é tornar o fluxo Windows → SketchUp confiável com desenhos reais de marcenaria. A ambição é ampliar para conjuntos, curvas e formas mais difíceis, mas suporte a móveis arbitrários, exportação nativa em DWG e uma versão Android pronta para uso não fazem parte da entrega atual.

## Ponto de partida

- **Instalado e conferido no Windows:** 0.6.15, branch `forma3d-0615-tampo-curvo-local`, código `d2ad8f8c55c4144a9aacc8957e31cdcac1c943f7`. O tampo semicircular foi exportado da instalação real e aberto no SketchUp 2025 como um componente editável. A versão 0.6.13 e a sessão anterior estão guardadas para retorno.
- **Próxima candidata, ainda não instalada:** branch `forma3d-qa-pdf-rapido`, correção de exportação SKP `d9cc8b741b64386b8be21f8ac9d175db65a44b79` sobre o candidato de complexidade `ac4d6bbba150a310d8e310619d612cbb7b42722b`. Base testada no Windows: `290fc10a77d4205d2681a9e58b12577d6dcc413b`. Use esta como base para o próximo trabalho, não o código antigo da branch principal.
- **ML de cotas:** branch `forma3d-experimento-cotas-ml`, commit `ea43252f68f9ac3a1d11b002b760f47c0f8817c8`. Protótipo de diagnóstico, desligado no produto. Na prova sintética, o primeiro palpite acertou 1.250 de 1.400; entre 776 sugestões aceitas pelo filtro, 25 estavam erradas. Não usar essas sugestões para preencher medidas automaticamente.

## O que o app faz e o que ainda falta

Objetivo: impor o mínimo de trabalho à pessoa. Importar PDF ou foto cotada, conferir medidas, perguntar só o necessário e exportar o móvel em peças editáveis para o SketchUp. Trabalhar offline e medir o desempenho da edição comercial em Windows com 16 GB de RAM e SketchUp aberto; 8 GB é a máquina disponível para desenvolvimento, não o requisito de produto.

- `app.py`: entrada, perguntas, prévia e fluxo de exportação.
- `vision.py`: PDF/OCR, evidências, cache por referência e uso do Qwen quando necessário.
- `native_panel.py`: leitura vetorial conservadora de uma chapa retangular em duas vistas. Se falta uma cota, destaca a vista correspondente, pede só aquela medida e retoma sem reler a referência.
- `advanced_panel.py`: variantes com cotas explícitas, de tampo único em U, painel frontal trapezoidal e estante de uma coluna com prateleiras posicionadas. Nenhuma dessas regras presume simetria, chuta alturas ou representa dois módulos como uma única peça.
- `engine.py` e `profile_geometry.py`: validação geométrica e exportação. A prévia de tampo semicircular não significa suporte a curvas livres ou a móveis complexos completos.
- Última rodada da candidata em Windows: **72 passaram e 3 não rodaram**. Num PDF sintético, uma pergunta sobre profundidade levou ao SKP de 1240 × 567 × 24 mm. Num único raster sintético com bastante margem branca, OCR de 0,278 s para 0,065 s. Não generalizar esses tempos para projetos reais.
- Não tratar estimativa, sugestão de ML ou caixa envolvente como medida confirmada. Cancelar o atalho se houver conflito ou a peça não for reconhecida; nunca liberar um modelo incompleto como técnico.

## Rodada de complexidade de 07/12/2026

- Foram testadas nove referências sintéticas idênticas na base e na candidata, com o Qwen desligado de propósito: SKPs confirmados por leitura do arquivo em **2 → 7** casos. Aprimorou o L, o U completo, o U com uma resposta sobre a largura do braço, o painel trapezoidal e a estante com oito componentes, incluindo quatro alturas diferentes de prateleira.
- Dois controles continuaram sem exportação: balcão em U feito de dois módulos e curvo com furo fechado. Não confundir bloqueio seguro com suporte a esses móveis, nem o teste determinístico com desempenho do Qwen.
- Na primeira rodada isolada, 94 passaram e 8 foram pulados. Depois, no Windows pessoal, **77 passaram e 3 foram pulados**; a candidata foi compilada e abriu em uma pasta separada, sem substituir a 0.6.15. O SKP da estante de oito peças e o do tampo em U foram abertos no SketchUp 2025. A estante preservou as quatro prateleiras e o tampo manteve o recorte, mas ainda mostra linhas de triangulação na face. A rodada seguinte corrigiu essas linhas sem preencher o recorte. Para repetir: `python complex_reference_suite.py` e `python -m unittest -v test_advanced_panel`. O pico de 221 MiB se refere à bateria local sem Qwen, não à versão com IA.

## Correção do SKP de recortes em U e L

- Cada lado largo do tampo virou uma face única no SKP; DXF/STL continuam com a malha anterior. O teste confere somente as arestas necessárias, o contorno e área das duas faces e as normais nos três planos, nos dois formatos de SKP.
- Windows pessoal de 8 GB, sem Qwen: **144 testes passaram e 6 ficaram de fora**. O roteiro de interface separado exportou o tampo em U após pedir somente a largura do braço direito e uma estante de oito peças. O SKP do tampo exportado pela janela foi aberto no SketchUp 2025: recorte aberto, face sem diagonais e cotas mantidas (184,6 × 100,8 × 2,8 cm). Não houve atualização da instalação 0.6.15. Próximo passo: casos inéditos autorizados e suporte a furos fechados e múltiplos módulos, sem adivinhar cotas. Rodar a bateria automatizada separadamente de roteiros locais que abrem a interface. No PC de 8 GB, executar uma tarefa de teste por vez e não combinar o modelo pesado e o SketchUp.

## Pacote portátil de avaliação

Existe um ZIP **Forma3D-0.6.15-Portatil-Teste-Windows.zip** (73,9 MB, SHA-256 `b0cce2a5d6db2e0235c69806b13e15c65e93ed390716003b94984e4469fe3b3c`). Usa a versão validada 0.6.15 e foi conferido ao abrir em uma pasta separada no PC pessoal. Não é o build de complexidade. Inclui dois PDFs fictícios, OCR em português/inglês, instruções e avisos de licenças. Não inclui instalador, Ollama ou Qwen, não inicia download e serve para o fluxo simples de prévia e SKP. Não foi executado no PC corporativo, e qualquer teste lá depende da política da empresa. Não usar arquivos de clientes para essa avaliação.

## Piloto de PDF e imagem em 07/12/2026

- Código da correção: `7cecf132a8700d8df5a4d34c516427ddde3eece4`. O PDF sem camada de texto agora segue o mesmo fluxo de OCR do PNG, em vez de confundir o cabeçalho de coordenadas com texto da prancha. O PDF com camada de texto continua priorizando suas cotas. A instalação 0.6.15 não foi alterada.
- `python image_holdout.py <pasta-saida>` gera 6 referências fictícias, em 4 formatos cada: PDF vetorial, PNG, PDF escaneado simulado e JPEG com inclinação/desfoque. Não é um teste com desenhos de clientes ou fotos reais. OCR real, Qwen desligado.
- Das 16 entradas com solução esperada, **8 → 9 exportaram corretamente**. Resultado final por formato: PDF vetorial 3/4, PNG 2/4, PDF escaneado 2/4, JPEG simulado 2/4. Em todos os formatos, o U pediu somente a largura do braço direito. Os 8 controles (cota conflitante e curva com furo) não exportaram; não se verificou esse bloqueio com Qwen ativo. Nenhum SKP gerado errou o gabarito, mas os formatos e a amostra são pequenos.
- Não generalizar a estante da rodada anterior: uma nova prancha com cabeçalho/rodapé e três prateleiras não passou em nenhum formato, e o tampo em L fez perguntas extras nas variantes rasterizadas. Investigar como isolar o quadro de cotas e se o OCR está lendo reforços, etiquetas ou medidas indevidamente.
- No PC de 8 GB o conjunto geral teve **145 aprovados e 6 pulados**. O próximo teste deve usar referências reais autorizadas e anônimas (PDF técnico, print e foto de desenho) com gabarito; sem abrir vários programas juntos nem colocar arquivos privados no GitHub.

## Primeiro teste privado com renders e legendas reais

- O PDF recebido tinha três páginas, duas delas com dois itens por página. Testei as páginas inteiras e cinco recortes de itens, cada um também como imagem sem camada de texto. O caminho leve não exportou nenhum SKP: todos chegaram à etapa de interpretação visual. Isso não mede o Qwen 9B, que não foi iniciado por disponibilidade de RAM no PC de 8 GB.
- Renders com medidas globais não são vistas técnicas completas. O próximo passo é separar automaticamente itens por legenda e interpretar grupos dimensionais com ordem explícita (por exemplo, largura × altura × profundidade e unidades omitidas nas cotas subsequentes). Conservar contagens e espessuras como dados separados, não como dimensões externas. A partir daí, montar prévia onde houver evidência e pedir somente cotas internas essenciais. Testes de regressão devem usar pranchas fictícias equivalentes, sem reproduzir o material privado no repositório.


- Reteste local com Qwen 9B na mesma máquina de 8 GB, após fechar as janelas do SketchUp e do Forma3D: análise de um recorte iniciada, RAM disponível 2,19 GiB → 0,27 GiB, motor encerrado preventivamente antes de resposta; nenhum SKP. Após encerrar, 2,74 GiB livres verificados. Testar IA leve separadamente ou 9B em uma máquina de 16 GB; não interpretar a interrupção como erro de reconhecimento do PDF.

## Prévia rápida por legenda de PDF

- A candidata nesta branch ganhou `caption_panel.py` e um caminho antes do OCR/Qwen em `vision.py`. Para um painel de MDF com ganchos em PDF com texto nativo, uma legenda com par de cotas explicitamente na ordem largura × altura e espessura declarada dá a prévia do volume da chapa. Não deduzir contorno, furação, posição ou geometria dos ganchos. A prévia parcial bloqueia a exportação e oferece uma única ação para adicionar a vista cotada dos ganchos.
- O atalho recusa legenda ambígua, cotas conflitantes, formato complexo identificado, múltiplos grupos/itens reconhecidos ou texto truncado; a análise anterior continua nesses casos. Ainda não separa automaticamente móveis na mesma folha, não funciona pelo novo caminho em PDF escaneado/foto e não confirma um móvel completo.
- Prova com 12 PDFs fictícios: 12 volumes parciais com largura, espessura e altura corretas. Importação e análise sem janela: mediana de 8,5 ms no computador de teste Linux; tempo não medido no notebook do usuário. `python -m unittest -v test_caption_panel` cobre importação, cotas conflitantes, milímetros/centímetros/metros, bloqueio de exportação e pedido direcionado. Na bateria sem janela real: 131 passaram, 10 pulados; 17 testes de janela foram excluídos. A janela real precisa ser conferida no Windows.
- Na última observação do reteste com Qwen 9B, ele ainda estava em construção de peças após 42 minutos, sem prévia nem exportação. A conexão caiu antes da nova leitura, mas, quando voltou, a própria janela confirmou o erro de tempo limite, sem modelo. A instalação estável 0.6.15 não foi alterada.
- Retomar pelo mesmo recorte autorizado no Windows, sem enviá-lo ao repositório. Comparar estágio, cotas, tempo até mostrar a chapa e se a exportação parcial é bloqueada; só depois trabalhar na separação das legendas de vários móveis numa folha e no detalhamento com vistas adicionais.

## Vários móveis na mesma folha

- Candidata separa os títulos de móveis em blocos do PDF com texto nativo. Se houver vários títulos conhecidos, mostra uma lista e realça a legenda selecionada, sem juntar cotas ou pedir que a pessoa preencha um formulário.
- Só o volume do painel de MDF com legenda completa tem prévia nesta etapa. Gaveteiros e outros móveis podem aparecer na lista sem prévia; se os títulos estiverem no mesmo bloco, os blocos se sobrepuserem ou faltar cota, não atribuir geometria automaticamente. Não recorta imagens nem lê páginas escaneadas por este caminho; PDF girado mantém o fluxo anterior. Todas as prévias parciais seguem sem exportação técnica.
- A leitura direta e a lista podem abrir sem instalação do Ollama/Qwen, no fluxo de importação automática. Os demais caminhos do motor de visão não mudaram.
- Com `python -m unittest -v test_pdf_caption_items test_caption_panel`, foram conferidos dois painéis lado a lado e empilhados, combinação painel + gaveteiro, bloqueio de espessura emprestada, seleção e ativação sem perguntar pela IA. Bateria Linux sem janela real: 138 aprovados, 10 pulados, outros 17 testes de janela excluídos. Não é teste visual no Windows. Repetir com material autorizado no notebook antes de alterar a 0.6.15.

## Proteção contra cotas do móvel ao lado

- A via de legenda agora considera só a região do item, inclusive se apenas um título for reconhecido. Se as duas colunas caírem no mesmo bloco do PDF, só separam se suas linhas tiverem regiões horizontais distintas. Não encontrar a espessura na legenda do próprio painel continua sendo informação faltante.
- O controle de regressão gerou oito combinações: vizinho conhecido/desconhecido, ordem de inserção do texto normal/invertida, e chapa sem/com espessura própria. Nenhuma pegou a espessura do vizinho; as quatro resolvíveis deram somente prévia parcial, bloqueada para exportação. Ainda falta conferir a leitura com o PDF autorizado no notebook.

## Conferência da candidata no Windows pessoal

- A leitura por legenda foi adaptada para títulos numerados e notas de espessura após o acabamento e o fabricante do MDF. A amostra de regressão no código é fictícia; o PDF real e suas medidas ficam só no notebook.
- No PC de 8 GB, o PDF real recortado exibiu o volume parcial correto da chapa. A página inteira também separou o painel e o item vizinho; escolher outro item apagou a prévia anterior. A segunda página listou dois gaveteiros, sem gerar geometria; a terceira não entrou no atalho. Importação e análise no recorte: cerca de 0,05 s nesta única medição, sem Qwen nem OCR, antes de renderizar a janela.
- A interface Tk foi exercitada no Windows com o recorte e a página completa: prévia presente, exportação parcial bloqueada e nenhuma solicitação para baixar a IA. O arquivo instalado da versão estável 0.6.15 permaneceu intacto. Bateria Windows: 162 passaram, 5 pulados. Um roteiro local legado foi excluído por não ser teste unitário. O próximo passo em código é diferenciar gaveteiros na lista e extrair suas cotas externas explícitas sem atribuir dimensões internas ou posições de gavetas.

## Primeira prévia de gaveteiros pelas cotas externas

- O caminho local de PDF nativo agora lê gaveteiros com três cotas e ordem explícita (LAP ou LPA). A lista distingue duas legendas iguais pelo número de gavetas, quando explícito e não conflitante, e pela largura. Cotas internas, rodízios, ferragens e a posição das gavetas não são inventados. A caixa só representa o volume externo e mantém a exportação bloqueada.
- No Windows pessoal de 8 GB, os dois gaveteiros da mesma página autorizada foram selecionados separadamente na interface Tk. As três cotas e a contagem de cada um bateram com o gabarito privado; nenhum acionou OCR, Qwen ou a exportação. Importar e preparar a prévia da página levou cerca de 0,06 s na medição sem janela. O arquivo do app instalado 0.6.15 não mudou.
- Bateria Windows: 166 passaram e 5 pulados. Testes focados: `python -m unittest -v test_caption_drawer test_pdf_caption_items test_caption_panel`. A próxima etapa é reconhecer frentes e divisórias em uma vista frontal cotada e conferir as espessuras em corte, antes de oferecer um SKP editável.

## Peças cotadas em vista frontal e corte lateral

- Prova inicial com PDF nativo: o mesmo bloco de legenda precisa conter a origem comum (canto inferior esquerdo frontal), a vista frontal cotada e o corte lateral cotado. A vista frontal dá X, Z, L e A de cada peça numerada; o corte dá Y e P da mesma peça. Frente e divisória são chaves separadas e os valores precisam trazer unidade. Veja o exemplo sintético em `test_drawer_details.py`.
- A candidata valida origem, correspondência entre vistas, limites, cotas conflitantes, sobreposição e contagem declarada. Se algo não confere, mantém só o volume externo e indica por quê. Não junta anotações de dois itens. As peças medidas aparecem em prévia parcial; gavetas completas, corpo e ferragens ainda não são produzidos nem exportados por esta via.
- Um desenho fictício foi importado pelo fluxo da interface Tk no Windows e gerou duas frentes e uma divisória corretas, sem IA. Em teste interno do gravador, o mesmo conjunto preservou três componentes separados em SKP; não foi aberto no SketchUp e não é um arquivo de fabricação. No PDF autorizado, as legendas só dão medidas externas e contagens, então o app preserva apenas essas prévias.
- Windows: 171 testes passaram, 5 pulados. A instalação 0.6.15 permaneceu intacta. Próximo: aceitar anotações de vistas em arquivos/páginas distintos quando houver identificação inequívoca do mesmo item, sem exigir marcações de posição inventadas. Depois disso, provar um gaveteiro completamente cotado até o SketchUp.

## Vista frontal e corte em PDFs separados

- Em uma cópia de teste no notebook pessoal, o fluxo **Adicionar vistas cotadas do gaveteiro** cruzou o PDF principal, a vista frontal e o corte lateral sem iniciar OCR, Qwen ou configuração de IA. Os três PDFs precisam ter texto nativo, o mesmo código explícito `Referência do móvel: …`, e, nos PDFs de detalhe, a origem e as peças identificadas como na prova anterior. Não usar o nome do arquivo, contagem ou posição na página como identificação. Nesta etapa, só um gaveteiro no PDF principal; não há fusão automática a partir da lista de uma folha com vários itens.
- O teste fictício gerou duas frentes e uma divisória idênticas nas duas ordens de envio. Referência, origem ou cotas conflitantes e vista faltante preservam a última prévia segura e exibem o motivo. A exportação do conjunto incompleto continua travada.
- Reproduzir com `python -m unittest -v test_drawer_view_links`. Bateria Windows: 175 passaram e 5 foram pulados. A instalação 0.6.15 permaneceu intacta. O PDF real original continua só com as duas prévias externas, porque não traz essas vistas cotadas. No próximo passo, comprovar a leitura em uma prancha de marcenaria real com vista frontal/corte, antes de aceitar formatos menos estruturados.

## Caderno de cotas para comparar a IA com e sem exemplos

- Rodar `python caderno_cotas.py ./caderno --generate --baseline` em pasta nova. São 20 PDFs fictícios: 8 exemplos com respostas e 12 folhas de avaliação em diretório separado, sem gabarito junto dos PDFs. O gabarito reservado associa medidas e contagens ao móvel único, esquerdo ou direito e lista cotas a perguntar. Inclui painéis, estantes, gaveteiros, unidades mistas, dados ausentes, conflito, ordem ambígua e vizinhos com cotas diferentes. Não há documentos reais neste conjunto.
- Primeira referência no Windows de 8 GB: o caminho leve de PDF nativo, sem OCR nem Qwen, reconheceu 10 dos 16 itens e acertou 24 dos 55 campos verificáveis, deixando 31 sem preencher; nenhum chute neste conjunto. É a leitura do atalho já integrado, não o resultado do modelo de IA nem da reconstrução final. O adaptador leve não mede as perguntas do app; o avaliador aceita perguntas estruturadas nas previsões da IA.
- Próximo ensaio: usar o mesmo modelo local, os mesmos desenhos reservados e os mesmos limites nas duas rodadas. Na primeira não mostrar exemplos; na segunda mostrar só os 8 exemplos corrigidos. Não entregar o gabarito reservado ao modelo. Salvar um JSON por rodada no formato do exemplo, mantendo `kind`, `fields` (medidas em mm) e `ask`. Pontuar com `--predictions resposta.json`, comparar acertos por móvel, erros silenciosos, omissões e perguntas, e registrar tempo e RAM separadamente. Não iniciar treinamento antes desse comparativo.

## Comparativo local: Qwen leve com e sem exemplos

- No Windows de 8 GB, a variante Qwen3.5 0.8B (digest de execução `de63045f29755d4721c09d54c9b45c2dadb644f4fd7d604d4cac90d96049971c`) completou as 24 chamadas (12 folhas reservadas × 2 condições) com temperatura zero, mesma imagem e texto de legenda por posição. O único acréscimo foi mostrar os 8 exemplos corrigidos na segunda condição. O gabarito reservado foi lido somente na pontuação, não em prompts. Tamanho de amostra limitado; sem atualizar pesos, sem documentos reais e sem alterar a IA da versão instalada.
- **Sem → com exemplos:** itens identificados corretamente 8/16 → 16/16; campos certos 22/55 → 34/55; campos errados 4 → 4; cotas inventadas 1 → 2; perguntas certas 0/7 → 5/7; perguntas extras 2 → 21. O atalho nativo anterior acertava 24/55 sem inventar, mas só tentava os casos explicitamente suportados. Não concluir que os exemplos tornam o resultado confiável para medidas.
- Tempo mediano por folha: 8,99 s sem exemplos e 6,70 s com exemplos nesta execução. O mínimo observado de RAM livre durante a rodada foi 1,02 GiB. O ensaio mede leitura assistida por legenda; não mede fotos sem texto, exportação nem produção. O modelo de teste foi baixado para diretório separado; o fluxo de inferência usou somente a porta local.
- Repetir com `python caderno_ia_ab.py ./caderno ./ab-qwen08 --images --timeout 40`, preparando previamente um Ollama separado na porta local 17798 com o modelo do ensaio. Não instalar o modelo na versão estável. Próxima melhoria: exigir evidência verificável por cota e retirar perguntas cujas respostas já estão na prancha. Comparar com um segundo lote novo antes de incorporar ou treinar a IA.

## Conferir a cota antes de aceitar a resposta da IA

- `cota_confirmada.py` é a camada experimental de evidência para legendas nativas já isoladas por móvel. Confirma o mesmo item, tipo, eixo, unidade e valor; conflito retém só o eixo afetado, sem copiar a cota do móvel ao lado. Preserva as linhas usadas e gera perguntas apenas para eixos sem prova. Não conecta a IA ao gerador 3D nem libera a exportação.
- Reproduzir o replay sem carregar o modelo: `python caderno_ia_validada.py ./caderno ./ab-qwen08/com.json ./placar-validado.json`. Nas mesmas 12 folhas sintéticas, a filtragem conservou 34/55 acertos e rejeitou os 4 campos incorretos e as 2 invenções; as perguntas extras caíram de 21 para zero. A recomposição só com cotas escritas e verificadas chegou a 55/55 e pediu as 7 cotas necessárias. Isso é regressão no mesmo lote, não validação de móveis arbitrários. Seis testes de conflito, eixo e origem das cotas passaram no Windows.
- Verificação independente de transferência: as legendas do painel e dos dois gaveteiros do PDF autorizado confirmaram as medidas externas e contagens esperadas no notebook, sem ler/escrever dados do cliente no Git. Não foi possível inferir interiores ausentes. A instalação estável não mudou.
- Próximo: avaliar em novo lote com disposições gráficas, dimensões em linhas de cota, rasterização/fotos e casos que o app realmente não pode resolver. Só promover ao fluxo do 3D depois de medir erros silenciosos fora dos exemplos atuais.

## Lote novo: PDF nativo, escaneado e foto simulada

- `python caderno_raster_novo.py ./pranchas` gera nove pranchas fictícias inéditas para a primeira checagem, cada uma em três versões. O texto é nativo em uma, rasterizado dentro do PDF em outra e degradado por redução de resolução, leve rotação/perspectiva e compressão em JPEG na terceira. Há títulos e unidades variados, cotas ausentes ou contraditórias e um controle com dois móveis em um recorte.
- Antes do ajuste, o verificador ignorava o grupo com o prefixo “Dimensões externas:” e deixou três dados em branco até no PDF nativo. Corrigido com novo teste de regressão, sem aceitar dimensões de embalagem. A segunda passagem de OCR em inglês também perdeu esse rótulo numa foto simulada; repetir em português e inglês, com nitidez diferente entre as passagens, recuperou as cotas sem fazer substituições de caracteres.
- Windows pessoal de 8 GB, depois da correção: PDF nativo **25/25**, escaneado **25/25**, JPEG simulado **24/25**. A única omissão foi uma contagem de prateleiras. Nenhum valor errado/inventado; nos dois formatos rastreados as seis perguntas de medida previstas foram as únicas feitas. O controle de dois móveis no mesmo recorte foi rejeitado pelos três caminhos. Doze testes focados passaram.
- Uma e duas passagens tiveram os mesmos totais no lote final. Teste unitário bloqueou um dígito discordante, mas executar duas vezes o mesmo motor pode repetir o mesmo erro. A concordância só vale para prévia assistida, não autoriza exportar. Foi simulação, não foto real; não alterar a instalação 0.6.15. Próxima prova: imagens reais autorizadas e cotas em linhas/setas, além de desenhos maiores que não obedeçam a uma legenda padrão.

## Regressão combinada no Dell

- Após preparar o piloto físico (`2b489ef699ed37ce647c39addc1691f6bce23cf2`), rodei `python -B -m unittest discover -q` numa cópia temporária das fontes de QA de OCR, com os fixtures Windows e sem importar o roteiro manual `test_local_complex_gui.py`. **194 casos: 188 passaram, 6 pulados, nenhuma falha**, em 11,444 s. Esse tempo é da suíte, não da geração de um móvel.
- Binário instalado 0.6.15 com o mesmo SHA-256 antes e depois. Nada foi atualizado. Isso não substitui rodar as pranchas fotografadas e verificar o SKP no SketchUp.

## Piloto físico de cotas em linhas

- [Pranchas e roteiro](test_fixtures/piloto_foto_cotada/README.md): três painéis fictícios imprimíveis, sem legenda de dimensões, com caso completo, sem espessura e com largura em conflito. Compare fotos de frente e inclinadas, mantendo o gabarito fora do aplicativo; abra e meça no SketchUp os SKPs esperados.
- Material preparado sem o Dell, com conferência estática dos rótulos contra o gabarito. Impressão, captura física e SKP ainda não executados; sem alterações na candidata executável ou na instalação 0.6.15.
- No Dell, converti o desenho para três PDFs vetoriais e três PNGs de controle com as cotas nas linhas. As **6 entradas** chegaram ao caminho da IA no código atual (modelo bloqueado de propósito nesta prova, portanto não foi medido se ele conseguiria completar). Nos PDFs o texto preservou os números; nos PNGs, o OCR não preservou todas as cotas, incluindo a altura girada. Não se gerou SKP nem se mediu a segurança da IA no caso conflitante. O leitor de vetores existente exige outra disposição de vistas e unidade junto a cada número. Próxima correção: tratar unidade global e ligar o texto à linha e à vista, sem adivinhar eixo ou valor. Repetir com `python test_fixtures/piloto_foto_cotada/controle_digital.py` antes de usar fotos físicas.

## Cotas em setas e unidade global no PDF vetorial

- A leitura direta agora cobre uma chapa retangular vertical com vistas frontal e lateral rotuladas, terceira vista superior opcional e declaração explícita da unidade da folha. Sem converter distâncias do desenho em medidas. Só confirma o número quando a linha tem marcas nas duas pontas e sua extensão encosta no contorno da vista certa; número solto ou sem unidade não entra.
- Na mesma cópia Windows, os três PDFs de controle seguiram sem OCR/Qwen: completo (1274 × 22 × 603 mm XYZ), incompleto pediu só espessura e retomou após 17 mm (983 × 17 × 481 mm), e conflito bloqueou a geração até confirmar 1168 ou 1186 mm. Também foi conferida a variante em centímetros com outros valores. Três SKPs gerados pelos testes foram validados por leitura de vértices e contagem de componentes, com três eixos corretos e um componente cada. Isso não significa que o SketchUp foi aberto nesta rodada.
- Teste reproduzível: `python -B -m unittest -v test_elevation_pdf`. Bateria completa Windows: **199 casos, 193 passaram, 6 pulados, nenhuma falha**, 11,609 s. A 0.6.15 instalada manteve o hash. Sem empacotar ou instalar a correção; o caminho de PNG/foto não mudou. Próximo teste: recuperação de cotas verticais em imagem e validação física, sem promover número suspeito a medida confirmada.

## OCR de número em pé na imagem: diagnóstico

- No Dell, `python -B caderno_ocr_vertical.py` avaliou três PNGs nítidos e três JPEGs simulados das mesmas pranchas, sem IA. A leitura original não encontrou a altura escrita na vertical (**0/6**). Girar a página inteira acertou o texto esperado em **6/6**, mas trouxe vários números espúrios. O recorte em posição conhecida e depois girado acertou **4/6**: em um caso não encontrou o número e em outro confundiu 481 com 431.
- Resultado avalia só a presença do número correto no texto, não se ele pertence à altura ou ao móvel. Não integrar esse OCR como fonte de medida. Próximo passo: trazer as posições de volta para a imagem original e cruzar com a linha de cota, recusando leituras discordantes; validar em foto física, não JPEG simulado. Não alterei a instalação.

## OCR vertical localizado: evidência candidata, desligada no aplicativo

- `ocr_vertical_localizado.py` traz a posição dos números lidos após girar de volta para as coordenadas da imagem original. Faz duas leituras com o mesmo motor e pré-processamento diferente; descarta texto discordante, duplicado ou longe da linha vertical contínua com conectores transversais nos dois extremos. A orientação coberta é estreita, com texto à esquerda da linha; os conectores não provam ainda qual vista/peça é a dona da cota.
- No Dell, `python -B caderno_ocr_vertical.py` devolveu o número esperado em **6/6** dos seis controles já conhecidos (3 PNGs e 3 JPEGs simulados); descartou todos os candidatos extras desse lote. Cinco novos testes cobrem transformação, 481 × 431, leituras repetidas, falta de linha/conectores e múltiplas linhas. Bateria combinada: **204 casos, 198 passaram, 6 pulados**. O resultado é candidato para conferência, não medida confirmada. Não foi integrado, não gerou modelos e a instalação não foi alterada.
- Próximo passo: vincular candidatos a vistas e eixos com imagens inéditas, incluindo conectores que imitam cotas, rotações opostas e fotos físicas autorizadas. Conferir exportação editável no SketchUp offline numa candidata separada. Samuel pediu que só se avise pelo chat quando houver confirmação ponta a ponta, não sobre progresso intermediário.

## Trava para autovalidação de cotas na rota genérica de IA em raster

- Na rota genérica de imagem/PDF sem texto, uma cota da IA não pode conferir a própria resposta, mesmo quando aparece nas duas etapas. A análise usa as dimensões informadas e, nas referências mistas, as do texto nativo já reconhecidas de modo independente. Pergunta somente os eixos externos pendentes, retém a sessão e bloqueia a exportação/salvamento enquanto faltarem cotas. Cotas externas não provam recortes nem peças internas: o caminho genérico só libera uma caixa única integral de medidas coincidentes; o restante fica como prévia. Atalhos determinísticos existentes não foram alterados; revisar especificamente `panel_weak_axes` antes de considerar a aceitação de OCR por IA segura de modo geral.
- Controle digital P02 com IA simulada: 431 mm rejeitado quando faltou confirmação, com ou sem OCR contendo 481. Uma resposta de 481 mm retomou a sessão, o modelo errado foi corrigido e o SKP exportado pelo método da janela apresentou um componente de 983 × 17 × 481 mm ao ser lido pela biblioteca. Isso não é foto física, IA real, abertura da janela do Windows nem reabertura no SketchUp.
- Ensaio separado: `ocr_vista_revisao.py` ancora os dois extremos da linha vertical no contorno de uma vista fornecida pelo chamador, nos dois sentidos de rotação. Retorna apenas a região a realçar, nunca o número. Os testes rejeitam linha solta, altura deslocada, proprietários concorrentes e dois trilhos. Não está ligado ao app; não há detecção automática de vistas nem promessa de funcionamento em perspectiva.
- Linux sem janela: 181 passaram, 16 pulados e 17 provas de interface excluídas. Repetir `python -B -m unittest -v test_raster_ai_guard test_ocr_vista_revisao` no Windows. A instalação 0.6.15 não foi alterada. Para o próximo piloto, usar fotos físicas autorizadas, revisar a seleção de cota e abrir o SKP no SketchUp. A notificação continua condicionada ao fluxo completo offline.

## Rodada no Dell: foto pública com IA local e candidata Windows

- A autorização para atualizar foi dada em 07/12; mantive a instalação 0.6.15 sem substituir porque a prova ponta a ponta de foto ainda não passou. O hash do executável instalado permaneceu igual antes e depois. A cópia de teste com a trava de `b3617720d4c9dffeff8794f8fff873e0a9620967` foi compilada à parte e abriu a janela Forma3D no Windows. É uma cópia de teste, com OCR e sem modelo embutido.
- Windows: 41 testes selecionados executados, 38 passaram e 3 foram pulados. Separadamente, a [foto pública do croqui de moldura](https://www.popularwoodworking.com/editors-blog/planning-for-success/) foi analisada com OCR real e Qwen 3.5 0.8B já disponível no Dell, usando apenas loopback durante a inferência. Em 37,88 s, a foto não confirmou cotas; o app pediu os três eixos e bloqueou a exportação. Isso usa modelo leve de QA, não valida o modelo 9B do pacote.
- Com o controle digital P02, a exportação depois da confirmação gerou um componente de seis faces, 983 × 17 × 481 mm. A biblioteca oficial do SketchUp 2025 carregou o arquivo, mediu os três eixos e aceitou mover o componente em memória; a transformação foi desfeita e nada foi salvo. A interface do SketchUp não confirmou a abertura nesta rodada.
- Próximo: localizar foto física de um painel simples com gabarito completo, testar caminho positivo e parcial na interface da candidata, e abrir a saída na interface do SketchUp. Não confundir a foto negativa e o controle digital positivo com a mesma prova. Continuar sem substituir a versão instalada até validar a candidata.

## SKP de referência do PDF autorizado

- Adicionada ação separada para salvar **só o volume de referência** de um painel/gaveteiro com os três eixos vindos da legenda nativa, sem cotas em conflito e após confirmação explícita do usuário. Não usa sugestões da IA ou OCR como base; não exporta volumes sem eixos confirmados, perfis ou conjuntos de peças por essa ação. A exportação técnica de uma prévia parcial continua bloqueada.
- A ação gera um SKP com um componente editável, marcado como **NÃO FABRICAR** tanto no nome do arquivo quanto no componente. Não modela recortes, ganchos, gavetas, ferragens ou divisões que o PDF não cota. O teste com seleção alternada confirma que as cotas de itens diferentes não se misturam.
- Windows no Dell: 28 testes selecionados passaram. Na interface do app em execução de QA, selecionei individualmente o painel e os dois gaveteiros do PDF autorizado; salvei três SKPs de referência. A biblioteca oficial do SketchUp confirmou as cotas externas de cada arquivo, um componente de seis faces e edição reversível em memória. Um item sem eixos confirmados continuou com o botão desativado. Os arquivos do usuário ficaram no Dell. Isso não é validação de um móvel inteiro nem de foto em papel.
- A 0.6.15 instalada não mudou. Próxima etapa para o PDF: reconhecer só as peças demonstradas por vistas e cortes realmente cotados; conservar o volume como material de revisão e não preencher interiores por tamanho médio.

## Como provar que o pacote roda offline

- No pacote exato distribuído ao piloto, registrar arquivo e hash, versão do Windows, RAM e tempo. Em sessão de teste isolada sem internet externa e com loopback local, separar os resultados de três verificações: primeira abertura limpa; OCR local até o SKP editável reaberto; uma referência com gabarito que efetivamente aciona o modelo local.
- O portátil de 73,9 MB não contém Ollama/Qwen e, portanto, não pode provar o terceiro ponto. Usar o pacote com IA para esse teste. Preferir Windows com 16 GB para o piloto de IA e medir o pico de uso, sem tratar essa capacidade como validada antes do resultado. Não alterar a rede do notebook pessoal nem usar o computador corporativo como piloto.

## Próxima rodada

**IA intérprete:** manter Qwen 9B como candidato principal para o público-alvo com 16 GB (não é um mínimo comprovado). Comparar no mesmo corpus com Qwen 4B, opção leve para desenvolvimento, sem forçar o produto a caber no PC atual de 8 GB. Medir erros silenciosos, latência e pico de RAM com o SketchUp aberto.

1. Comparar a 0.6.15 e a candidata nos **mesmos desenhos inéditos**, dando prioridade a PDFs reais autorizados: chapa em formatos diferentes, armário, bancada em L e curva. Incluir cota ausente, conflito, furo e contorno não suportado.
2. Registrar por desenho: cotas corretas, perguntas necessárias/desnecessárias, tempo até exportar, memória no PC de desenvolvimento de 8 GB e numa máquina de referência de 16 GB, além dos componentes do SKP. Abrir um SKP representativo no SketchUp; não confundir validação por biblioteca com teste visual.
3. Só depois gerar e experimentar a atualização no Windows. Manter um retorno para a última versão estável; preservar modelo local, OCR e projetos. Limpar apenas instaladores antigos de teste após validar a atualização.
4. A cota de armazenamento do GitHub Actions já atingiu 100%. Preferir testes e compilação locais; não disparar compilação hospedada, enviar novos instaladores ao Actions ou mudar cobrança sem autorização.

## Teste reproduzível de partida

Em ambiente Python 3.12 isolado, instalar `requirements.txt` e `openskp==1.8.0`. Usar os dados de OCR português/inglês da instalação para testes reais e rodar no Windows para os testes da interface:

```text
python -m unittest -v test_native_panel test_semicircular_panel test_focused_live_references test_interface_focused test_single_panel test_auto_reference test_resume test_round_table test_geometry_evidence test_export_files test_export_layout test_profile_geometry
```

Anotar o que foi pulado e por quê. Não confundir uma execução bem-sucedida dos testes com uma instalação ou lançamento comercial.

## Manter este arquivo atualizado

Antes de encerrar cada etapa importante, atualizar este arquivo na branch ativa: última versão realmente instalada, commit testado, resultados/limitações, próximo passo executável e forma de retornar à versão estável. Quando a branch ativa mudar, atualizar também o ponteiro `CONTINUAR.md` na branch principal. Guardar só o necessário para retomar; não incluir credenciais, dados de clientes ou desenhos privados.

## Prévia de fotos com cotas pendentes

- A estimativa do volume externo volta a aparecer quando os três eixos têm uma estimativa consistente, mas as perguntas, a confirmação humana e o bloqueio de exportação continuam. Eixos em conflito não entram na prévia. Cotas informadas prevalecem. Confirmar só o volume não autentica peças internas nem perfis.
- A suíte de Windows deve usar os dados locais de OCR por `FORMA3D_TESSDATA` (o pacote carrega sua própria pasta `tessdata`). A falta desses dados no checkout explicava a falha do teste de importação de armário. Os testes anteriores de IA foram alinhados ao fluxo de confirmação, sem remover a cobertura da correção de geometria, da aritmética, do cache e da prioridade da medida digitada.
- Windows/Dell: 213 testes rodaram, 203 passaram e 10 foram pulados. O PDF privado continua gerando os mesmos volumes de referência (não de fabricação). Isso não valida fotos físicas arbitrárias, nem substitui a prova ponta a ponta com SketchUp e modelo local definida acima. A 0.6.15 instalada continua intacta.

## PDF de catálogo é a prioridade principal

- No Dell isolado, a versão de teste agora identifica os cinco itens do documento privado nas três páginas. Pelo texto nativo, mantém o painel e dois gaveteiros e separa os três grupos explicitamente cotados do armário. Cada trecho gera seu próprio SKP numerado, marcado NÃO FABRICAR. A biblioteca oficial do SketchUp 2025 conferiu o volume e um componente editável em cada um dos seis arquivos de referência. Não são seis móveis: os três trechos pertencem a um armário e o app não confirma arranjo ou posição de montagem.
- A estante aparece na lista e reaproveita as três medidas impressas, mas sem adivinhar a ordem. A interface solicita letras L/A/P na ordem da própria legenda e não gera arquivo sem confirmação. Testes de duas ordens e unidades mistas com dados sintéticos; no PDF real, o cancelamento mantém o botão de exportação desativado. A geração de caixas não prova altura das prateleiras, divisões ou peças de fabricação.
- Rodada completa no Windows: 217 testes, 207 passaram, dez pulados. A 0.6.15 instalada não foi substituída. Somente código, testes sintéticos e resultados agregados neste repositório; o PDF e seus arquivos derivados permanecem no Dell.
- Continuar durante a noite conforme autorização do Samuel: priorizar documentação de catálogo desse tipo, seleção inequívoca por item, perguntas específicas e geometria das peças quando cotada, antes de fotos de papel avulsas. Verificar se alguma ilustração traz vistas cotadas reconhecíveis, não deduzir marcenaria oculta de render. Se só houver perspectiva sem cotas adicionais, prever a transferência da seleção para uma vista frontal/corte cotado e validar ligação entre item e desenho, sem misturar peças. Aplicar atualização apenas se candidata passar fluxo ponta a ponta e houver retorno à versão estável.

### Conferência das imagens incorporadas

- A candidata nova foi compilada e abriu no Dell em pasta separada; o executável instalado não mudou. Revisei visualmente as três páginas e fiz OCR local, restrito às seis ilustrações. São perspectivas/renderizações, não vistas técnicas cotadas. Os números soltos que o OCR atribuiu às imagens do armário/gaveteiro não têm marcações reais de cota e foram descartados.
- Para a estante ilustrada como conjunto, falta também verificar se o volume cotado refere-se a uma unidade ou ao conjunto, antes de duplicar ou dimensionar montagem. O próximo ajuste deve confirmar o escopo do volume sem pressupor repetição. Para o armário a imagem mostra três paredes em U, mas não associa explicitamente os três comprimentos a esquerda/fundo/direita, nem informa a solução das quinas. Não encaixar os três SKPs como se fossem o armário. Para painel e gaveteiros, o render ajuda a identificar o arranjo visual, mas não prova posição de ganchos ou cotas das frentes.
- Para a próxima rodada no Dell, a cópia da última candidata e as provas do PDF estão no subdiretório de QA de catálogo `qa-catalogo-cinco-20261207`, ao lado do diretório de referência autorizado. `qa_catalog_real.py` testa UI com o PDF sem IA e não exporta a estante quando a leitura da ordem é cancelada; `native_reference_check.py` testa cada SKP com a API local. Não subir esses dados privados ao repositório.

### Escopo das estantes no PDF

- O aparelho de QA agora pede confirmação também de unidade versus conjunto quando a legenda diz “estantes”. Confirmar a ordem dos eixos não basta nesse caso. A exportação de referência não duplica peças e identifica no SKP o escopo selecionado. O teste Tk com PDF sintético confirma: cancelar escopo mantém o botão desativado; confirmar conjunto libera apenas o SKP de referência rotulado, não exportação técnica. O PDF real não recebe confirmação inventada e permanece com a estante pendente.
- A candidata com essa confirmação também abriu no Dell em `candidate-scope`, separadamente. Bateria final: 218 testes, 208 aprovados e dez pulados. A instalação 0.6.15 permaneceu íntegra. Próximo passo não é mudar a ordem da estante por palpite: vincule ao item uma vista cotada ou acrescente revisão explícita dos cortes e montagem do armário, quando houver evidência suficiente.
- Samuel agora tem o atalho `Forma3D - Teste PDF` na área de trabalho do Dell. Ele aponta para uma cópia separada já aberta e verificada, sem motor de IA incluso, destinada à leitura de PDF e SKP de referência. A 0.6.15 não foi tocada. Preserve esse atalho se criar novas candidatas ainda não validadas.

## Vistas cotadas vinculadas dentro de um catálogo

- Em PDFs com diversos móveis, o gaveteiro selecionado pode receber PDFs nativos de frente e corte lateral quando a legenda e as duas vistas têm a mesma referência única, no formato `Referência do móvel: GD-417` (exemplo sintético). Exige origem frontal e cotas por peça nas duas vistas. Quando faltar uma vista ou a referência não combinar, preserva o volume ou a última prévia conferida. Não mistura gaveteiros vizinhos; código duplicado no documento não habilita a associação.
- A ação separada **Salvar peças para revisão (.skp)** gera só as frentes e divisórias demonstradas. Não libera exportação técnica; o nome do arquivo e os componentes dizem NÃO FABRICAR. Em um catálogo sintético com dois gaveteiros, o primeiro gerou três componentes editáveis; a validação com a biblioteca oficial do SketchUp no Dell verificou as dimensões e conseguiu mover cada componente em memória, desfazendo a edição. Provou também rejeição de referência errada e separação do outro item.
- No PDF de trabalho, as legendas não trazem uma referência única e as imagens continuam sendo renders. O app detectou novamente os cinco itens e gerou os seis volumes anteriormente comprovados, sem criar as peças nem preencher a estante. A 0.6.15 e o atalho Forma3D - Teste PDF não devem ser substituídos por esta rodada ainda. Cópia separada de QA em `qa-catalog-link-20261208`.
- Próximo: avaliar um fluxo assistido de vinculação quando há uma vista cotada mas o documento original não possui ID, ou dar instruções explícitas para identificar a prancha. A associação não pode usar apenas a posição na página ou seus números “01/02”. Continuar sem enviar documentos privados ou acordar Samuel.
- Rodada noturna das 22h (MS): o executável do catálogo com anexos abriu na pasta de teste. Na suíte de Windows, 220 casos, 210 passaram e dez foram pulados. Verificados novamente seis SKPs do PDF privado, cada um com um componente editável no SDK. A instalação estável permanece íntegra; não mexi no atalho de Samuel.

## Rodada de 01h (MS): anexos em etapas

- O catálogo agora guarda a primeira vista cotada pelo gaveteiro selecionado, durante a análise atual, e informa a vista que ainda falta. Frente e corte podem ser enviados juntos ou em etapas. Um PDF errado não apaga a vista já guardada e não mistura itens. Depois de validar o par, enviar só uma vista nova não substitui a prévia; para uma revisão das cotas, adicionar as duas juntas. Exigir a mesma referência do móvel, a mesma origem frontal e peças verificáveis continua obrigatório.
- Alteração em `5b11bec2e32526ea366593a6b28012aadb49afd4`. Teste Tk com dois gaveteiros fictícios avançou de frente → PDF errado → troca de seleção → corte correto: três peças cotadas só no item certo e exportação técnica bloqueada. SDK oficial conferiu dimensões e edição reversível dos três componentes sintéticos. No PDF privado, confirmados novamente os cinco itens, seis volumes de referência com medidas exatas e um componente editável cada; a estante não foi exportada sem confirmação. Nada do PDF saiu do Dell.
- 220 testes no Dell: 210 passaram e dez foram pulados. Executável separado abriu em `qa-catalog-sequencial-20261208\candidate\Forma3D`, SHA-256 `E859E8F8BE74731D5D020C0394D0FD46EB8E8AC0682D82A1DAF51FDFC4F680AB`. Conferidas, sem mudança, a 0.6.15 e a cópia Teste PDF da área de trabalho.
- Próxima rodada: priorizar melhoria que opere no PDF real sem supor cotas: lista/estado dos itens por página ou revisão guiada do que falta, distinguindo o armário como um item de três trechos. Testar no Dell. Se não houver desenho cotado suplementar, não associar renders por código repetido nem alegar reconstrução completa. A atualização ao Samuel é no acompanhamento separado da manhã.

## Rodada das 04h (MS): revisão dirigida e atalho de teste atualizado

- Na lista do catálogo, **Revisar o que falta** distingue volume externo, peças cotadas para revisão e medidas pendentes. No PDF real: painel pede vista frontal que localize ganchos; gaveteiros pedem frente e corte cotados; estante pede ordem das três cotas e se valem para unidade ou conjunto; armário pede planta cotada que localize os três trechos e detalhe as quinas. A página identifica o armário como **um item**, sem unir ou posicionar seus três volumes. A ferramenta não tenta completar o 3D técnico a partir de render.
- Código `e018a2cd01d34713f7c82942e48e90940baa7e73`. No Dell, a revisão foi acionada pelo botão Tk nas sete linhas das três páginas (cinco itens reais). Após cancelar a confirmação da estante, ela continuou sem volume. Os outros seis SKPs foram reabertos pelo SDK oficial, passaram por conferência dimensional e permitiram editar e desfazer o deslocamento do componente. Regressão: 210 passaram, dez pulados; teste adicional de dois armários na mesma página também passou em execução separada. PDF e SKPs reais ficaram no Dell.
- A candidata abriu compilada e após a cópia de instalação. **Forma3D - Teste PDF** na área de trabalho foi atualizado para a revisão em instalação separada, SHA-256 `1C12E4D4C11C59CD86EAB861314236E182EFE8A6165BA45C84068A920B8C0140`. A edição 0.6.15 permaneceu intacta; instalação de teste anterior preservada, com atalho de retorno validado. A prova de clique/exportação no PDF foi feita com a janela Tk da mesma versão do código; no executável instalado foi verificada a abertura, não repetidos os cliques.
- Próximo marco depois da atualização ao Samuel: conseguir uma frente e corte realmente cotados de um gaveteiro para testar a exportação de peças individuais com material real (o sucesso em catálogo sintético não prova isso). Para o PDF atual, as vistas que faltam são mais úteis que aumentar o número de tentativas com o mesmo render. Rodadas noturnas encerradas; aviso combinado fica no acompanhamento da manhã.

## 08/12, após o relatório: pranchas públicas com cotas reais

- Testei a folha 3 da Câmara Legislativa do DF (GAV) e a folha 17 do CREA-PR (gaveteiro de copa), sem usar o PDF privado. Ambas têm frente e corte. Na primeira, as cotas gráficas não aparecem como texto selecionável; na segunda, a página tem 205 palavras numéricas decimais e contém outros móveis. A versão instalada não conseguiu associar peças automaticamente nas duas referências com a IA desligada.
- Alteração `acef102e62469800af0e48dc9657c6b84778a633`: se as legendas nativas identificam nominalmente a frente e o corte de um gaveteiro, o novo fluxo de revisão abre sem pedir instalação de IA. Não adivinha cota, não mistura cotas de móveis vizinhos e não libera SKP. Solicita recortes das vistas correspondentes para a análise seguinte. Controles com frente/corte de móveis distintos continuam sem vínculo. Em ambos os PDFs públicos, o caminho retornou a instrução sem chamar a IA; 31 regressões passaram, duas foram puladas (incluem dependências de ambiente). Dell offline; sem novo build Windows e sem atualizar o atalho nesta rodada.
- Fontes, que não precisam ser copiadas para o repositório: [CLDF, p. 3](https://www.cl.df.gov.br/documents/5665546/28875887/Desenho%2BT%C3%A9cnico%2BMobiliario_permanente_final%2B-%2BANEXO%2BII%2Bdo%2BTR.pdf/48c29ca0-94d7-17c1-eab1-a83b1513cbbe?t=1701868507446&version=1.1#page=3), [CREA-PR, p. 17](https://www.crea-pr.org.br/ws/wp-content/uploads/2023/10/Anexo-B-Projeto-Arquitetonico.pdf#page=17).
- Próxima ação: testar os recortes da frente e do corte no Dell; mapear cada cota à linha de chamada e à peça para validar um SKP por componente, sem converter texto numérico da página toda em dimensões.

## 08/12, checagem programada da manhã: reteste dos recortes

- O balanço da noite já foi entregue às 6h23 (MS), e a primeira rodada com duas referências públicas foi comunicada em seguida. Não repetir essas mensagens. Dell ainda offline; material privado não acessado. Nenhuma alteração na instalação.
- No recorte de planta da folha 3 da CLDF, a cota total .405 e os segmentos aparentes .018 + .39 + .018 dão 405 e 426 mm, diferença de 21 mm, **se** os extremos indicam a mesma extensão. Em profundidade, .52 e .025 + .46 + .018 dão 520 e 503 mm (17 mm). São discrepâncias de uma prancha pública, não do arquivo do Samuel. Confirme as linhas de chamada, não use a soma como substituição automática da cota total. A conferência foi visual, não reconhecimento automático pelo app.
- OCR da frente/corte da referência pública, isolados e ampliados, ainda falha em associar cotas; retirar linhas laranja e girar as cotas ajudou parte dos dígitos, mas não prova a peça correspondente. Importar PDF, adicionar os dois recortes e simular a IA indisponível agora preserva a revisão e solicita recortes legíveis/confirmar conflito, sem abrir a exportação. Reteste real passou nesse sentido; nenhuma peça foi gerada. Também passaram 10 dos 11 testes selecionados (desenho digital convertido em imagem, bloqueio de palpite, confirmação manual, captura em branco); a foto original local foi pulada no ambiente de nuvem.
- Próximo: validação Windows e associação por linhas de cota em vez de usar os números soltos do OCR. O caso acima serve como controle de conflito. Não substituir o Teste PDF do Dell com base apenas nos testes em nuvem.

## 08/12 (MS): gabarito positivo de gaveteiro para o próximo teste

- [FDE GV-02, Rev. 4 (Orlândia)](https://www.orlandia.sp.gov.br/novo/wp-content/uploads/2023/04/Item-25-GV02-1.pdf): folha física 8 tem tampo da caixa **434 × 500 × 18 mm** e base da caixa **370 × 462 × 18 mm**. Folha física 15 tem fundo da gaveta **325 × 430 × 6 mm**. Confirmados pelas cotas nos desenhos originais, não por escala nem por anotação de furação. São dimensões das peças, não posição de montagem.
- Na folha física 3, **434 × 500 × 566 mm** na Rev. 4 versus **434 × 500 × 567 mm** na [Rev. 2 (Silveiras)](https://silveiras.sp.gov.br/wp-content/uploads/2019/03/GV-02.pdf#page=3), ambas com código GV-02. A revisão é parte da identidade ao testar associação; não juntar vistas pelo código sozinho.
- `python qa_fde_gv02.py rev4.pdf rev2.pdf` confirmou as cinco leituras a partir dos arquivos públicos originais e recusou os PDFs trocados. O roteiro é um gabarito de teste com regiões revisadas manualmente, **não** o reconhecimento do Forma3D e **não** gera SKP. PDFs não foram incluídos no repositório; Dell e atalho não foram alterados.
- Próximo teste de aceitação: extrair as três peças de modo geral, registrar folha/vista de origem de cada cota e reabrir os SKPs individuais no SketchUp, sem afirmar furação ou montagem. Rejeitar a mistura Rev. 2 + Rev. 4. Manter CLDF como controle independente de cadeia conflitante.

## Teste Windows autorizado: três peças reais do GV-02

- No Dell, `python qa_fde_export.py rev4.pdf rev2.pdf skp-pdf-real` passou as cotas do gabarito conferido ao exportador do Forma3D. O SDK oficial do SketchUp reabriu três arquivos: tampo 434 × 500 × 18, base 370 × 462 × 18 e fundo de gaveta 325 × 430 × 6 mm. Cada SKP tinha um componente sólido de seis faces, editável; a translação de teste foi desfeita. São peças isoladas de **revisão**, sem furação, montagem ou fabricação.
- Controle automático: importando a folha geral (p. 3) e as folhas de peças (p. 8 e 15) do PDF original com o motor de IA deliberadamente indisponível, o aplicativo ainda recorreu à IA e não exportou nenhuma peça. A prova acima demonstra o exportador com associações de cotas já conferidas, não que o app leu a prancha sozinho. O próximo problema é ligar dimensão, linhas de chamada e nome da peça sem o gabarito.
- A atualização de testes não alterou o executável principal ou o atalho Teste PDF (hashes conferidos).

## 09/12 (MS): pasta para apresentação cedo

- **Forma3D - Apresentacao**, na área de trabalho do Dell pessoal: `Abrir Forma3D para a demo.lnk`, `LEIA PRIMEIRO.txt`, catálogo fictício `01 - Catalogo de demonstracao.pdf`, frente `02 - Frente cotada.pdf`, corte `03 - Corte lateral cotado.pdf` e `Modelos de reserva/Forma3D_REVISAO_NAO_FABRICAR_gd-417.skp`. Não há material privado ou dados de empresa nessa pasta. A pessoa já recebeu essa orientação no chat.
- Atalho da demo aponta para o Teste PDF instalado (SHA-256 `1C12E4D4C11C59CD86EAB861314236E182EFE8A6165BA45C84068A920B8C0140`), validado que abriu. A versão 0.6.15 e o atalho Teste PDF original ficaram intactos. A automação Tk da mesma versão abriu o catálogo pelo comando de importação, selecionou gaveteiro nº 1, importou 02+03 juntos, salvou o SKP pela ação “Salvar peças para revisão”. SDK oficial conferiu os três componentes do arquivo salvo: 410 × 18 × 185, 380 × 21 × 215, 19 × 420 × 535 mm. Sem internet/IA nesse fluxo; exemplo fictício parcial, não fabricação.
- A pasta de teste no Dell é `qa-demo-briefing-20261209` sob o mesmo diretório temporário de QA. Para retestar o gerador `qa_demo_09.py`, apontar para uma pasta **nova** (não sobrescrever o kit em uso). Verificador `check_demo.py` no mesmo diretório; receber caminho ao SKP como argumento. A suspensão do Dell foi pausada enquanto na tomada até 6h45 MS, sem mudar plano ou tela.
- Antes da reunião, conservar o kit e revisar o fluxo de apresentação. Se houver tempo, avançar com provas num caminho separado, sem atualizar à última hora. Não confundir o piloto demonstrável com reconstrução automática do PDF privado.

## Madrugada da apresentação: leitura automática de chapas reais

- Código `0241728568a99f405520ba34add1560285a52fc6` identifica chapas de contorno retangular em PDF vetorial com vista/perfil e título explícito. Lê medidas escritas junto às linhas de cota associadas aos contornos; não usa escala para gerar medida. Cotas conflitantes e vistas ambíguas são recusadas. Sem furar/usar usinagem, ferragens ou posição na montagem; o botão **Salvar chapa para revisão (.skp)** é separado da exportação técnica.
- Pelo botão de importação do app no Dell, abriram as páginas 8/15 da [GV-02 Rev. 4 da FDE](https://www.orlandia.sp.gov.br/novo/wp-content/uploads/2023/04/Item-25-GV02-1.pdf). Sem gabarito fixo, OCR ou IA nesse caminho, o app reconheceu e exportou 434 × 500 × 18, 370 × 462 × 18 e 325 × 430 × 6 mm. Reabertos no SDK do SketchUp: cada arquivo tinha um componente editável e as seis faces; teste de deslocamento desfeito. A abertura do executável compilado e da cópia instalada foi testada separadamente da prova Tk de importação/exportação.
- O novo caminho ficou fechado nos outros documentos varridos: Rev. 2, CJA-01B (até 33 páginas), CLDF. Não dizer que foram reconstruídos. A lógica anterior segue disponível. Regressão de duas cotas conflitantes no mesmo eixo passou; uma falha na validação de resposta vazia foi corrigida. Dos 226 testes no Dell, 216 passaram e dez foram pulados. PDF privado local e demo fictícia passaram controles anteriores.
- **Opção extra que já está na área de trabalho do Dell:** pasta **Forma3D - Teste Prancha Real**, com atalho **Abrir teste com prancha real**, instruções, dois PDFs de uma página recortados da prancha pública (a 1ª página de cada arquivo já inicia a leitura) e três SKPs de reserva. Build isolado SHA-256 `9CAD7179B602FDF5552DBB0C9C66A8058034821507A1A1904922685188920D1F`. A pasta **Forma3D - Apresentacao**, sua versão e a 0.6.15 não foram alteradas. Recomendar a demo já combinada como padrão; o teste extra serve para mostrar uma prancha pública real se for oportuno.
- Status para a manhã: existe piloto comprovado nos escopos acima, não uma conversão geral de qualquer planta ou de todo o mobiliário a partir de render. Não enviar status agora: Samuel foi dormir. Reportar na checagem final antes da apresentação.

## Retestes da madrugada de 09/12 (MS): apresentação e variantes de prancha

- Às 00h e 03h, reimportamos os PDFs das duas pastas da área de trabalho, exportamos para diretórios temporários e mantivemos os arquivos entregues intocados. Conferimos a abertura dos dois executáveis e as dimensões dos SKPs (inclusive reservas) com o SDK oficial. A 0.6.15 permaneceu intacta.
- Em cópia isolada, agora lemos PDFs com rotação de página definida no arquivo e pranchas com o perfil à esquerda da vista. As folhas 8 e 15 da GV-02 Rev. 4 mantiveram as mesmas cotas em 90/180/270°. Pela interface, 90° e 270° exportaram novamente as três peças. Isso não corrige imagens viradas, que não passaram por este caminho.
- A prancha fictícia com perfil à esquerda foi reconhecida; a cota dupla conflitante continuou recusada mesmo girada, e as páginas de controle de Rev. 2, CJA-01B e CLDF não mudaram de resultado. Suíte existente: 216 passaram e dez foram pulados (226). Os cinco testes do módulo de chapas, incluindo três novos, passaram. Não foi compilada nem instalada uma nova versão para a apresentação.

## 09/12 (MS): dois manuais inéditos com listas de peças

- Marco: quando uma página de PDF vetorial tem lista de peças com colunas explícitas **Descrição, Comprimento, Largura e Espessura** e declaração em mm, `panel_table.py` associa as cotas pela posição de cada célula. A seleção destaca a linha no PDF e permite exportar uma chapa isolada para revisão. Não deduz número de peças, contorno de usinagem, encaixes nem montagem. Colunas conflitantes e nomes repetidos com dimensões diferentes não são adivinhados.
- [Roupeiro Brusque, Novo Horizonte, p. 1](https://cdn2.madeiramadeira.com.br/atributo/moveis-novo-horizonte/2913342-358-17467317596709.pdf#page=1): 16 linhas candidatas; testei pela interface a prateleira de gaveta 780 × 430 × 15 e o fundo 681 × 403 × 3 mm. [Roupeiro Sevila, p. 3](https://s3.amazonaws.com/staticvg.precode.com.br/lojas/lojaoriodopeixe/manuais/7413.pdf#page=3): 12 linhas candidatas; prateleira do maleiro 880 × 430 × 15 e fundo 361 × 348 × 2,5 mm. Os quatro arquivos foram abertos com o SDK oficial do SketchUp e as cotas conferidas; seleções em duas páginas originais, sem gabarito nem IA. No Sevila, é preciso escolher página 3 e Gerar 3D. Não usar os totais de linhas como prova de uma montagem completa.
- Controle independente: o [armário em U de Barra do Turvo, p. 46](https://www.cmbarradoturvo.sp.gov.br/public/admin/globalarq/licitacao/arquivo/fcdee079769909504596cc7d92db232b.pdf#page=46) e a prancha do roupeiro THB sem tabela XYZ ficaram sem peças automáticas; não adivinhar profundidade/espessura do primeiro ou cotas do segundo. Suíte no Dell: 223 passaram e 10 pulados (233).
- Samuel quer que a supervisora possa importar o próprio desenho. O arquivo dela não tinha sido fornecido. Usar essa referência como teste de aceitação, com compartilhamento autorizado e processamento local se for interno. Não trocar o arquivo dela por um exemplo pronto nem prometer conversão de qualquer PDF.

## 09/12 (MS): encontrar a única página cotada sem procurar manualmente

- Ao importar um PDF com 2 a 16 páginas, se a capa não tem dados suficientes e existe só uma lista de chapas reconhecível em outra página, o app abre essa página e já mostra os itens. Escopo intencional: não escolhe sozinho entre várias listas, não pula capa que já tem evidência nem muda a navegação de PDFs longos e fotos.
- Reteste na interface com os arquivos inteiros: Brusque abriu na primeira página; Sevila saiu da capa e mostrou a tabela da página 3 sem ajuste. Quatro SKPs reabertos e medidos no SDK nativo; suíte 227 passaram, 10 pulados; regressão de PDF privado no Dell confirmou a preservação das três exportações de referência testadas e o bloqueio da estante ambígua.
- Próxima etapa de qualidade: montar um móvel simples de ponta a ponta, usando frente, planta e corte cotados, sem fixar uma linha de produto. Só expandir a montagem após medir resultados em PDFs inéditos. Separar ausência de informação no desenho de falha de leitura; quando faltar uma cota ou vista, pedir apenas o necessário e não exportar como fabricação.

- Teste mais recente: manual Esmeralda (31 linhas, a unidade precisa ser confirmada); veja a seção dedicada em [VALIDACAO_ARMARIO.md](VALIDACAO_ARMARIO.md).

- Último avanço: [junção das vistas dentro do PDF](VALIDACAO_ARMARIO.md), validada em controles sintéticos. A próxima referência real é a prancha GAV da CLDF, página 3.

- Na prancha CLDF GAV, o leitor já reconhece as três alturas e a espessura das frentes. Não atribui largura, posição ou recuo. Veja [VALIDACAO_ARMARIO.md](VALIDACAO_ARMARIO.md).

- Rodada 8h30: manual AZ-2020 validado (12 linhas, dois SKPs de chapa). Próxima fonte gráfica: gaveteiro CREA-PR p.17, cujo teste separa cadeias da frente e do corte. Ver [VALIDACAO_ARMARIO.md](VALIDACAO_ARMARIO.md).

- Rodada 9h: a candidata passou a separar oito cotas impressas das vistas frontal e de corte do gaveteiro CREA-PR p.17. É uma leitura para revisão, sem conversão de unidade nem SKP; o próximo caso com medidas das chapas declaradas é CIN23019. Veja [VALIDACAO_ARMARIO.md](VALIDACAO_ARMARIO.md).

- Rodada 9h30: nesse primeiro caso CIN23019, cruzamos ficha, detalhe e vista para identificar dois tamanhos de frentes, três unidades. Só chapas avulsas para revisão; montagem e recuos não comprovados. Ver [VALIDACAO_ARMARIO.md](VALIDACAO_ARMARIO.md).

- No Dell, atalho **Abrir Forma3D - PDF novo**, na pasta **Forma3D - Teste com seu PDF**, aponta para a candidata CIN (SHA-256 `9E6E73E6FD03FF41FF87E6EDF838032467D326F1307787888C897770035163FC`). A mesma pasta tem **Exemplo publico - Gaveteiro CIN23019.pdf**. O executável abriu responsivo após copiar; pacote AZ anterior e 0.6.15 foram preservados. Próximo: provar origem e posições por cotas, considerar montagem parcial explícita sem deduzir o que falta.

- Rodada 10h: candidata de revisão lê as alturas nominais das frentes só quando a cadeia externa liga a base e o topo confirmados. A posição lateral e o recuo continuam sem confirmação; sem exportar montagem. Veja [VALIDACAO_ARMARIO.md](VALIDACAO_ARMARIO.md).

- Rodada 11h30: pareamento conservador por código da frente/corte B.I 02 em Aripuanã. Protótipo isolado, oito testes passaram; próximo passo é vincular as linhas de chamada. Sem novo SKP nem mudança no Dell. Veja [VALIDACAO_ARMARIO.md](VALIDACAO_ARMARIO.md).

- Rodada 12h: protótipo encontrou as duas cotas horizontais impressas (3 e 7) no recorte verificado do corte B.I 02 em Aripuanã; 15 testes passaram. Ainda não classifica automaticamente os planos nem exporta. Veja [VALIDACAO_ARMARIO.md](VALIDACAO_ARMARIO.md).

- Rodada 12h30: dois rótulos horizontais do corte B.I 02 foram vinculados aos três contornos, com frente compartilhada; 23 testes passaram. A região ainda é conferida manualmente e a semântica é manual. Veja [VALIDACAO_ARMARIO.md](VALIDACAO_ARMARIO.md).

- Rodada 13h: protótipo localizou o corte B.I 02 na página inteira e recuperou duas cotas sem coordenadas manuais. Foram 29 testes, incluindo controle real em que a rota se abstém. Ainda sem integração ou SKP. Veja [VALIDACAO_ARMARIO.md](VALIDACAO_ARMARIO.md).

- Rodada 13h30: importação da página real agora entrega as cotas do corte B.I 02 na lista de revisão da candidata. 31 testes passaram; saída sem peças e exportação não abriu diálogo no teste de lógica. Interface visual e Windows ainda não testados. Veja [VALIDACAO_ARMARIO.md](VALIDACAO_ARMARIO.md).

- Rodada 14h30: [Porto Esperidião, p. 73](https://transparencia.camaraportoesperidiao.mt.gov.br/fotos_licitacao/2.pdf#page=73) mostrou recuo explícito, mas frente e corte divergem na altura. Regressão permaneceu sem pareamento indevido; 32 testes passaram. Veja [VALIDACAO_ARMARIO.md](VALIDACAO_ARMARIO.md).

- Rodada 15h: em [Gramado, pp. 76–77](https://gramadotur.rs.gov.br/wp-content/uploads/2022/02/Anexo-08-%E2%80%93-Plantas-Baixas-%E2%80%93-Loja-F%C3%ADsica.pdf#page=76), protótipo agrupou frente e cortes AA/BB/CC por legenda, cada folha em separado, apesar da rotação. Cotas e geometria ainda não importadas por esse protótipo. Veja [VALIDACAO_ARMARIO.md](VALIDACAO_ARMARIO.md).

- Rodada 15h30: leitor de cotas verticais confirmou 235/235 na p. 76 e 225/225 na p. 77 de Gramado, após selecionar manualmente as colunas. 45 testes passaram; não gera 3D. Veja [VALIDACAO_ARMARIO.md](VALIDACAO_ARMARIO.md).

- Rodada 16h: as duas colunas de cota nas pp. 76–77 de [Gramado](https://gramadotur.rs.gov.br/wp-content/uploads/2022/02/Anexo-08-%E2%80%93-Plantas-Baixas-%E2%80%93-Loja-F%C3%ADsica.pdf#page=76) foram localizadas e lidas sem caixa manual. 51 testes passaram; candidatos só para revisão, ainda sem atribuição formal à vista e sem exportação. Veja [VALIDACAO_ARMARIO.md](VALIDACAO_ARMARIO.md).

- Rodada 16h30: em [Rio Novo, p. 14](https://www.camararionovo.mg.gov.br/licitacoes/projeto_executivo.pdf#page=14), leitor associou a altura impressa 1.97 ao contorno externo do armário na página inteira. 55 testes passaram; sem outras dimensões ou SKP. Veja [VALIDACAO_ARMARIO.md](VALIDACAO_ARMARIO.md).

- Rodada 17h: na página 14 de Rio Novo, leitura confirmou 1.74 e 0.50 no mesmo contorno da planta, além de 1.97 no contorno da Vista 1. 56 testes passaram; pareamento entre vistas ainda conferido manualmente, sem modelo novo. Veja [VALIDACAO_ARMARIO.md](VALIDACAO_ARMARIO.md).

- Rodada 17h30: em [Rio Novo, p. 14](https://www.camararionovo.mg.gov.br/licitacoes/projeto_executivo.pdf#page=14), a planta e a Vista 1 foram vinculadas pelo número do detalhe e pela seta da vista. Protótipo reuniu 1740 × 500 × 1970 mm para volume externo de referência, sem exportação. 59 testes passaram. Veja [VALIDACAO_ARMARIO.md](VALIDACAO_ARMARIO.md).

- Rodada 18h: Rio Novo agora chega a um SKP de referência de 1740 × 500 × 1970 mm pelo fluxo de importação/exportação em teste local; OpenSKP confirmou um componente de seis faces. 60 testes passaram, sem janela Windows ou alteração do Dell. Veja [VALIDACAO_ARMARIO.md](VALIDACAO_ARMARIO.md).

- Rodada 18h30: no corte BB de Rio Novo, protótipo confirmou duas prateleiras com 440 mm de profundidade e 30 mm de espessura, sem usar a largura de vão. Sem exportação de prateleiras; 63 testes passaram. Veja [VALIDACAO_ARMARIO.md](VALIDACAO_ARMARIO.md).

- Rodada 19h: a importação de Rio Novo liga o corte BB à planta e apresenta duas prateleiras. Com larguras simuladas no teste, exporta duas chapas avulsas editáveis; sem largura confirmada não exporta a peça. Próximo: priorizar montagem de um móvel reto com larguras, alturas e posições comprováveis, usando uma prancha nova completa se faltarem em Rio Novo. Veja [VALIDACAO_ARMARIO.md](VALIDACAO_ARMARIO.md).

- Rodada 19h30: no [armário-nicho POUPEX](https://www.poupex.com.br/wp-content/uploads/sites/21/2024/10/SC-022689-Moveis-Marcenaria.pdf#page=14), leituras da cadeia lateral (quatro inscrições 1,8) e nota de prateleiras (25 mm) ficam lado a lado na revisão, sem converter unidades automaticamente. Não exporta. 69 testes passaram. Priorizar um móvel reto com caderno coerente. Veja [VALIDACAO_ARMARIO.md](VALIDACAO_ARMARIO.md).

- Rodada 20h: [Ryobi](https://dk.ryobitools.eu/RyobiTools/media/MediaLibrary/News/How-to-Bookshelf.pdf#page=2) forneceu onze chapas brutas distribuídas em seis linhas reconhecidas com quantidade e espessura; duas unidades em uma sétima linha não receberam dados emprestados. Um SKP avulso de prateleira conferido. Próximo candidato [Baton Rouge](https://www.brwoodworkers.com/wp-content/uploads/2014/08/Bookshelf-PDF-Plans.pdf): vistas e recuos cotados, conferir divergências e polegadas antes de usar. Veja [VALIDACAO_ARMARIO.md](VALIDACAO_ARMARIO.md).

- Rodada 20h30: a [estante Baton Rouge](https://www.brwoodworkers.com/wp-content/uploads/2014/08/Bookshelf-PDF-Plans.pdf#page=4) já tem quatro prateleiras modeladas e posicionadas em um SKP de revisão, com cotas transcritas manualmente e conferidas nas vistas, sem escala. O código é um protótipo reutilizável, sem ligação ao leitor do app. Próximo: automatizar leitura de pelo menos uma cadeia cotada deste PDF raster ou validar laterais e fundo separadamente, sem misturar as travessas duplicadas. Veja [VALIDACAO_ARMARIO.md](VALIDACAO_ARMARIO.md).

- Rodada 21h: leitor OCR do [corte Baton Rouge](https://www.brwoodworkers.com/wp-content/uploads/2014/08/Bookshelf-PDF-Plans.pdf#page=5) recupera o encaixe, recuos e extensão do rasgo, substituindo quatro campos manuais no teste de prateleiras. Alturas ainda manuais. Próximo caso prioritário: [gaveteiro Studio 1202](https://studio1202.com.br/wp-content/uploads/2020/07/projeto-gaveteiro-live.pdf), importação nativa de base não lista as onze peças métricas. Veja [VALIDACAO_ARMARIO.md](VALIDACAO_ARMARIO.md).

- Rodada 21h30: [Studio 1202](https://studio1202.com.br/wp-content/uploads/2020/07/projeto-gaveteiro-live.pdf#page=1) entrou no app com oito linhas cotadas e onze unidades separadas por corpo/gaveta. Conferidos oito SKPs avulsos desta página, sem IA ou montagem. Priorizar leitura e validação da gaveta pronta p.3 (288 × 377 × 120 mm da caixa com frente no comprimento, sem usar como altura da frente); só então ligar corpo, gaveta e porta. Veja [VALIDACAO_ARMARIO.md](VALIDACAO_ARMARIO.md).

- Rodada 22h: o OCR da figura rasterizada do [Studio 1202, p.3](https://studio1202.com.br/wp-content/uploads/2020/07/projeto-gaveteiro-live.pdf#page=3) confirmou 288, 120, 359 e 377 mm, coerentes com a lista. Caixa e frente foram distinguidas, ainda sem 3D novo. Próximo: provar encaixes da caixa da gaveta e apoiar no corpo só com posição comprovada. Veja [VALIDACAO_ARMARIO.md](VALIDACAO_ARMARIO.md).

- Rodada 22h30: a perspectiva do [Studio 1202, p.3](https://studio1202.com.br/wp-content/uploads/2020/07/projeto-gaveteiro-live.pdf#page=3) permitiu revisar a topologia da caixa. Protótipo independente gerou quatro componentes editáveis após informar **0 mm apenas como valor de teste** para a altura do fundo; sem esse valor não exporta. OpenSKP conferiu origens e medidas; 90 testes passaram. Continua sem frente, ferragens ou integração Windows. Próximo: validar posição da gaveta e frente por cotas explícitas, ou usar outro projeto publicado que forneça os referenciais. Veja [VALIDACAO_ARMARIO.md](VALIDACAO_ARMARIO.md).

- Rodada 23h: em um [PDF público novo da Kreg](https://learn.kregtool.com/wp-content/themes/kreg-cms/prince.php?action=download&author=Woodshop+Diaries&plan_id=26481&plan_name=kreg-workbench-with-drawer&template=project_plan#page=10), a lista e a instrução de montagem confirmam cinco peças com o fundo aplicado por baixo. Cotas transcritas, sem medida simulada; primeiro SKP desse arranjo medido no OpenSKP. 93 testes passaram. Próximo: [armário de linho da Kreg](https://learn.kregtool.com/wp-content/themes/kreg-cms/prince.php?action=download&author=Woodshop+Diaries&plan_id=4639&plan_name=diy-cane-door-linen-cabinet&template=project_plan#page=20) tem o mesmo tipo de fundo e a frente com avanço de 3/4″ por lado e 1/2″ no topo. Verificar espessura real da moldura, datum do topo e encaixe, sem usar a escala. Veja [VALIDACAO_ARMARIO.md](VALIDACAO_ARMARIO.md).

- Rodada 23h30: [armário de linho da Kreg](https://learn.kregtool.com/wp-content/themes/kreg-cms/prince.php?action=download&author=Woodshop+Diaries&plan_id=4639&plan_name=diy-cane-door-linen-cabinet&template=project_plan#page=20). A caixa e as quatro peças da moldura frontal do novo desenho viraram nove componentes posicionados, conferidos no OpenSKP. Cotas transcritas; espessura da moldura preencheu o teste em 19,05 mm, referência para o estoque 1×3, não cota específica da frente; em branco, SKP bloqueado. 96 testes passaram. Próximo: ligar leitura ao app ou validar a posição dessa gaveta em relação ao corpo sem inferir um recuo que a prancha não dá. Veja [VALIDACAO_ARMARIO.md](VALIDACAO_ARMARIO.md).

- Rodada 00h: a importação de [Studio 1202, p.3](https://studio1202.com.br/wp-content/uploads/2020/07/projeto-gaveteiro-live.pdf#page=3) agora mostra as cotas da caixa conferidas com a lista de p.1, sem chamar IA ou executável de OCR avulso. Em teste local com PATH vazio, importação e análise em 1,4 s; 99 testes focados passaram. Sem exportar nessa tela, porque a posição das peças ainda falta. Próximo: pergunta pontual para a altura do fundo e validação no Windows, mantendo a instalação do Dell. Veja [VALIDACAO_ARMARIO.md](VALIDACAO_ARMARIO.md).

- Rodada 00h30: a revisão da [p.3 do Studio 1202](https://studio1202.com.br/wp-content/uploads/2020/07/projeto-gaveteiro-live.pdf#page=3) já liga o leitor de cotas ao botão “Salvar caixa para revisão”. Confirma o encaixe e pede somente a altura do fundo em mm, sem valor padrão. Botão e diálogos simulados; OpenSKP confirmou quatro chapas com a altura simulada de 6,5 mm. 102 testes passaram. Não inclui a frente nem o corpo do móvel. Próximo: um teste com PDF que explicite o fundo e teste de janela Windows em cópia separada, sem alterar a 0.6.15. Veja [VALIDACAO_ARMARIO.md](VALIDACAO_ARMARIO.md).

- Rodada 01h: conferência somente leitura no Dell. A candidata atual tem os dois arquivos de idioma (ENG/POR) idênticos aos usados no teste; os seis testes de importação e SKP passaram no Linux com PATH vazio. O Dell não executou a candidata nova nesta rodada, nem trocou atalho. Novo controle prioritário: [gaveta Hertoolbelt](https://learn.kregtool.com/wp-content/themes/kreg-cms/prince.php?action=download&author=Hertoolbelt&plan_id=6468&plan_name=classic-3-drawer-nightstand&template=project_plan#page=13), pp.13–15, fundo rente entre os topos e frente com painel recuado. Veja [VALIDACAO_ARMARIO.md](VALIDACAO_ARMARIO.md).

- Rodada 01h30: frente da gaveta da [prancha Hertoolbelt](https://learn.kregtool.com/wp-content/themes/kreg-cms/prince.php?action=download&author=Hertoolbelt&plan_id=6468&plan_name=classic-3-drawer-nightstand&template=project_plan#page=15) exportada com cinco componentes. Painel central a 6,35 mm da face frontal e rente atrás; dados de referência transcritos da lista e detalhe, sem medida simulada. 105 testes passaram. O encaixe no móvel segue pendente. Veja [VALIDACAO_ARMARIO.md](VALIDACAO_ARMARIO.md).

- Rodada 02h: confronto nominal do [projeto Hertoolbelt](https://learn.kregtool.com/plans/classic-3-drawer-nightstand/): 12,7 mm por lado para a caixa, 1,5875 mm por lado para a frente decorativa centralizada e 6,35 mm de recuo nominal da frente em relação aos pés. Cotas transcritas; nada exportado como móvel montado, pois a posição exata da caixa em profundidade e as alturas não foram comprovadas. Próximo controle: o [PDF Wide 3 Drawer Nightstand, p.11](https://learn.kregtool.com/wp-content/themes/kreg-cms/prince.php?action=download&author=Houseful+of+Handmade&plan_id=30069&plan_name=wide-3-drawer-nightstand&template=project_plan#page=11) explicita posições da própria caixa, não só da corrediça. Ver [VALIDACAO_ARMARIO.md](VALIDACAO_ARMARIO.md).

- Rodada 02h30: no novo [PDF Wide 3 Drawer Nightstand, pp.7 e 9–12](https://learn.kregtool.com/wp-content/themes/kreg-cms/prince.php?action=download&author=Houseful+of+Handmade&plan_id=30069&plan_name=wide-3-drawer-nightstand&template=project_plan#page=11), confirmei em SKP a posição dos quatro envelopes da caixa e da frente decorativa, com cotas transcritas. O fundo tem 3,175 mm de liberdade nominal por eixo horizontal e ficou de fora, sem impor centralização. Próximo: reconhecer essas cotas e referências direto do PDF e modelar perfis dos rasgos apenas com extensão comprovada. Ver [VALIDACAO_ARMARIO.md](VALIDACAO_ARMARIO.md).

- Rodada 03h: leitor de texto de instalação da gaveta extrai cinco cotas e registra a página, distingue recuo da caixa de posição da corrediça e não libera exportação técnica. Passou em PDF de teste gerado e no texto indexado da [p.11 publicada](https://learn.kregtool.com/wp-content/themes/kreg-cms/prince.php?action=download&author=Houseful+of+Handmade&plan_id=30069&plan_name=wide-3-drawer-nightstand&template=project_plan#page=11), separadamente; o arquivo original recusou download e não foi testado de ponta a ponta. A lista e as cotas do vão ainda são entradas externas. Veja [VALIDACAO_ARMARIO.md](VALIDACAO_ARMARIO.md).

- Rodada 03h30: no [manual original Benetil, p.6](https://product-hub-prd.madeiramadeira.com.br/880322/documents/a2d9e3eb-115b-4bee-9f88-806e4d12c2b59535benetilferragemtamreal.pdf#page=6), o OCR local leu 5 mm e vinculou à corrediça em relação à frente da gaveta, não à posição da caixa no móvel. Páginas vizinhas não produziram essa cota; sem SKP técnico. Próximo: mostrar a evidência como observação de ferragem na revisão de importação e manter separado o caso positivo de posicionamento da caixa. Veja [VALIDACAO_ARMARIO.md](VALIDACAO_ARMARIO.md).

- Rodada 04h: a importação da [p.6 do manual Benetil](https://product-hub-prd.madeiramadeira.com.br/880322/documents/a2d9e3eb-115b-4bee-9f88-806e4d12c2b59535benetilferragemtamreal.pdf#page=6) abre a nota de corrediça na revisão, destaca o trecho, pede o corte que posicione a caixa e não permite salvar SKP só a partir da ferragem. PDF real + callbacks da tela simulados; sem instalação no Dell. Próximo: um desenho real com a posição da própria caixa para validar o caminho positivo. Veja [VALIDACAO_ARMARIO.md](VALIDACAO_ARMARIO.md).

- Rodada 04h30: no [catálogo TANDEM em português, p.33](https://somapil.com/docs/source/Catalogos_digitais_2019/Catalogo_Tandem.pdf#page=33), o leitor separa largura interna com tolerância, comprimento nominal e comprimento de gaveta interna dependente da espessura frontal. Leitura nativa no PDF real; cálculo demonstrativo com parâmetros de teste, sem assumir largura externa ou posição. Não libera SKP. Veja [VALIDACAO_ARMARIO.md](VALIDACAO_ARMARIO.md).

- Rodada 05h: primeiro caso positivo de estante estrutural inteira na trilha offline de QA. Do [PDF original Small Bookcase Plan](https://www.assembleandearn.com/wp-content/uploads/2026/11/small-bookcase-plans.pdf), o leitor extraiu lista e instruções sem transcrição e exportou oito componentes posicionados. O OpenSKP conferiu dimensões e origens, com espessura nominal do fundo marcada. O app instalado e a abertura no SketchUp oficial ainda não foram validados. Veja [VALIDACAO_ARMARIO.md](VALIDACAO_ARMARIO.md).

- Rodada 05h30: a candidata liga o [PDF da estante](https://www.assembleandearn.com/wp-content/uploads/2026/11/small-bookcase-plans.pdf) à prévia e ao botão “Salvar estante para revisão (.skp)”, sem pedir cotas ou chamar IA. A exportação técnica segue bloqueada e a falta da página de alturas volta para diagnóstico. Teste com o PDF original, callbacks de tela simulados e reabertura OpenSKP. Próximo: teste de janela real e SketchUp no Dell, sem substituir a versão instalada. Veja [VALIDACAO_ARMARIO.md](VALIDACAO_ARMARIO.md).

- Rodada 06h: Dell conectado, mas acesso somente leitura. Atalho continua apontando para a candidata CIN anterior, sem instalação nem abertura no SketchUp. O SKP de revisão da estante foi regenerado, reaberto no OpenSKP com oito peças e disponibilizado em anexo no chat. Próximo: abrir esse SKP no SketchUp e validar a candidata em cópia separada. Veja [VALIDACAO_ARMARIO.md](VALIDACAO_ARMARIO.md).

- Rodada 06h30: no PDF independente [Bookshelf Build Plan](https://toolsandshop.com/wp-content/themes/tools-site/assets/printables/bookshelf-plans.pdf), a leitura nativa da lista identificou oito chapas em quatro linhas e conferiu o envelope com a vista. Sem alturas das prateleiras cotadas, o protótipo não reaproveitou a montagem do exemplo anterior nem exportou SKP. Trabalho na nuvem; não usar o Dell em 10/12 conforme indicação de Samuel. Veja [VALIDACAO_ARMARIO.md](VALIDACAO_ARMARIO.md).

- Rodada 07h: a segunda estante da Tools & Shop agora abre com um diagnóstico local que exibe oito chapas, as medidas de cada linha, as páginas da lista/vista e pede apenas as cotas de posição da base/prateleiras e do rodapé. Sem modelo ou exportação. O PDF recortado sem a vista não recebe a marca de lista conferida. 131 testes na nuvem; sem uso do Dell em 10/12. Próximo: PDF real inédito com as posições explicitadas. Veja [VALIDACAO_ARMARIO.md](VALIDACAO_ARMARIO.md).

- Rodada 07h30: no [armário Shaker, pp. 19–21 do PDF](https://www.popularwoodworking.com/app/uploads/2010/10/Mar04WM.pdf#page=21), um leitor de QA para o layout publicado cruzou lista, perfil e texto de montagem e gerou duas prateleiras posicionadas para revisão. OpenSKP conferiu cotas e origens. O importador normal ainda não reconhece essa prancha; sem armário completo ou teste no Dell. Ver [VALIDACAO_ARMARIO.md](VALIDACAO_ARMARIO.md).

- Rodada 08h: o leitor de QA do Shaker localiza a lista pelos títulos de coluna e as cotas pelo perfil e elevação, em vez de posições fixas na folha. Repetiu a mesma montagem parcial com páginas renumeradas, deslocadas e redimensionadas. Cota contraditória ou ausente segue bloqueada. 135 testes na nuvem; próximo: integrar a revisão ao importador sem liberar fabricação. Veja [VALIDACAO_ARMARIO.md](VALIDACAO_ARMARIO.md).

- Rodada 08h30: ao selecionar p.21 do PDF Shaker, a candidata já abre a prévia offline e oferece um botão separado para salvar só as duas prateleiras em SKP de revisão. Importação sem a lista não gera modelo nem SKP; exportação técnica segue bloqueada. 137 testes na nuvem, interface simulada e arquivo conferido no OpenSKP. Próximo: validar em outro PDF realmente independente e testar no Windows quando o Dell voltar. Veja [VALIDACAO_ARMARIO.md](VALIDACAO_ARMARIO.md).

- Rodada 09h: no [PDF escaneado do TRF1, pp. 28–29](https://www.trf1.jus.br/trf1/conteudo/files/20130002_SRP_Aquisi__o%20de%20estantes%20madeira.pdf#page=29), a candidata atual não ligou as cotas às peças. Um teste local separado leu sete cotas do desenho e conferiu 2050 mm de altura com o memorial, mas quatro rótulos de 20 mm ficaram sem leitura confiável. Sem dividir a diferença pela escala e sem SKP. Próximo: melhorar leitura das cotas curtas encostadas nas linhas de chamada. Veja [VALIDACAO_ARMARIO.md](VALIDACAO_ARMARIO.md).

- Rodada 09h30: no PDF escaneado do TRF1, o leitor de QA separou a tinta das linhas acima dos dígitos e confirmou quatro rótulos de 20 mm. A cadeia frontal agora fecha em 2050 mm e localiza as faces inferiores das três prateleiras fixas a 1140, 1440 e 1740 mm. Sem largura/recuos confirmados, sem SKP; próximo: expor o diagnóstico ou procurar cotas horizontais explícitas. 15 testes focados na nuvem. Veja [VALIDACAO_ARMARIO.md](VALIDACAO_ARMARIO.md).

- Rodada 10h: a página 29 do escaneado TRF1 já mostra as três alturas na revisão da candidata quando o Tesseract local está disponível. A mensagem pede largura, profundidade e recuos da prateleira e não gera modelo. Sem leitor, informa a limitação em vez de estimar ou chamar IA. 143 testes na nuvem; sem instalação no Dell. Veja [VALIDACAO_ARMARIO.md](VALIDACAO_ARMARIO.md).

- Rodada 10h30: o leitor embutido, com os dados de OCR do app, recuperou toda a cadeia do TRF1 sem executar Tesseract separado. As três alturas aparecem mesmo com o executável externo desabilitado; remover um rótulo voltou a bloquear. 17 testes focados na nuvem. Próximo: testar o executável Windows em instalação limpa e buscar um segundo escaneado para medir generalização. Veja [VALIDACAO_ARMARIO.md](VALIDACAO_ARMARIO.md).

- Rodada 11h: no segundo desenho brasileiro escaneado, Volta Redonda p.28, o leitor embutido conferiu vidro de 10 mm com o memorial de quatro prateleiras; não confirmou os rótulos de altura devido à baixa resolução. A revisão mostra somente o que foi comprovado, sem modelo ou SKP. 20 testes focados na nuvem. Próximo: escaneado independente com detalhe de posição legível ou prancha vetorial com cotas horizontais suficientes. Veja [VALIDACAO_ARMARIO.md](VALIDACAO_ARMARIO.md).

- Rodada 11h30: novo PDF uCAD. O importador offline conferiu dez chapas, as unidades arredondadas e o início lateral das prateleiras a 18 mm da face externa esquerda. O documento não especifica as alturas das prateleiras ou o recuo frontal do rodapé; nenhum SKP foi liberado. 23 testes focados; sem uso do Dell. Veja [VALIDACAO_ARMARIO.md](VALIDACAO_ARMARIO.md).

- Rodada 12h: no PDF uCAD, o protótipo oferece revisão das quatro prateleiras quando forem informadas as alturas faltantes e confirmado que a frente é rente. Manteve medidas de corte e X vindos do PDF, sem pedir nem estimar o rodapé. SKP de teste verificado com alturas simuladas, não lidas do desenho; modelo técnico bloqueado. 25 testes focados na nuvem. Veja [VALIDACAO_ARMARIO.md](VALIDACAO_ARMARIO.md).

- Rodada 12h30: na [prancha 7b/8 de Porto Esperidião, p. 76](https://transparencia.camaraportoesperidiao.mt.gov.br/fotos_licitacao/2.pdf#page=76), conferência manual encontrou cotas laterais e de recuo para o módulo superior. O importador local não vinculou as cotas vetoriais às prateleiras desenhadas como imagem. Sem SKP ou chamada externa; próximo passo é cruzar extremos das cotas com as bordas da imagem e tratar a indicação de 18 mm versus a cota local de 20 mm antes de exportar. Veja [VALIDACAO_ARMARIO.md](VALIDACAO_ARMARIO.md).

- Rodada 13h: protótipo de QA associa automaticamente as cotas impressas 1,03/0,02/1,03 da frente, 0,07/0,48 do corte superior e 0,44 da prateleira central às linhas vetoriais corretas da prancha de Porto Esperidião, em regiões de teste selecionadas. Sem medir por escala; ainda não liga as linhas às bordas do móvel na imagem, nem entra no importador. 22 testes focados passaram. Próximo: usar as guias para confirmar as bordas rasterizadas. Veja [VALIDACAO_ARMARIO.md](VALIDACAO_ARMARIO.md).

- Rodada 13h30: no corte de Porto Esperidião p. 76, cruzamento experimental liga a cota impressa de 480 mm à borda dianteira da prateleira superior selecionada e a de 440 mm à central. Trocar as cotas entre linhas falha. A seleção da faixa ainda é feita no teste, e não se comprovaram as bordas traseiras, as espessuras ou a montagem. 25 testes focados passaram; sem SKP ou Dell. Veja [VALIDACAO_ARMARIO.md](VALIDACAO_ARMARIO.md).

- Rodada 14h: novo [PDF público Kreg 431002](https://www.kregtool.com/on/demandware.static/-/Library-Sites-RefArchSharedLibrary/default/dw098c67f0/project-plan/adjustable-shelf-bookcase-431002.pdf), pp. 2–3. A candidata já lê a lista fracionária em polegadas, distingue duas prateleiras fixas das duas ajustáveis e confirma a posição lateral e o alinhamento frontal das fixas. O plano deixa a altura a escolher; revisão informa o que falta sem exportar SKP. 19 testes focados offline, nenhum no Dell. Veja [VALIDACAO_ARMARIO.md](VALIDACAO_ARMARIO.md).

- Rodada 14h30: no plano Kreg, o botão de revisão pede apenas as duas alturas ausentes e preserva dimensões e alinhamento lidos do PDF. Um SKP de teste com alturas simuladas abriu no OpenSKP com duas prateleiras editáveis e cotas conferidas. Não inclui o restante do móvel e mantém exportação técnica bloqueada. 20 testes focados; sem Dell. Veja [VALIDACAO_ARMARIO.md](VALIDACAO_ARMARIO.md).

- Rodada 15h: novo [PDF Classic Oak](https://www.woodworkersjournal.com/wp-content/uploads/Classic-Bookcase-Plan.pdf#page=4), pp. 3–4. Leitor separado de QA liga quatro cotas aos respectivos rasgos e lê também o encaixe lateral e o recuo. As alturas nominais do topo dos rasgos são 114,3/457,2/800,1/1143 mm. O projeto alerta que a espessura real pode diferir da nominal; não houve exportação nem integração ao importador. 21 testes focados. Veja [VALIDACAO_ARMARIO.md](VALIDACAO_ARMARIO.md).

- Rodada 15h30: leitura Classic Oak agora funciona pela importação offline da página cotada, sem recorte manual. A revisão mostra quatro alturas, posição lateral e recuo; alerta da espessura real e do apoio no encaixe, sem SKP. A folha repaginada e deslocada também passa com as instruções; isolada, não confirma as posições. 24 testes focados, sem Dell. Veja [VALIDACAO_ARMARIO.md](VALIDACAO_ARMARIO.md).

- Rodada 16h: a revisão da Classic Oak agora pode salvar quatro chapas posicionadas após informar espessura medida e confirmar o alinhamento com a borda superior cotada do encaixe. Com espessura simulada de 18,25 mm, o OpenSKP confirmou as quatro peças; sem fabricação ou móvel completo. 25 testes focados passaram, sem mudança no Dell. Veja [VALIDACAO_ARMARIO.md](VALIDACAO_ARMARIO.md).

## Piloto opcional de leitura leve de painel
O modo experimental usa Qwen 0.8B local já preparado e não altera o 9B
padrão. Veja a configuração no README. É limitado a uma chapa retangular
em imagem com vistas identificadas. A IA sugere cotas, não confirma
nenhuma: todos os campos começam vazios e a revisão só é gerada após
digitação explícita na mesma referência. A segunda leitura OCR pode
bloquear uma possível duplicidade, mas não garante que toda contradição
seja detectada.

A prova Linux com referência sintética manteve exportação bloqueada
quando faltou espessura e quando duas espessuras foram lidas perto da
vista superior. Após confirmar três cotas do controle completo, o
exportador gerou um SKP de revisão de 1200 × 18 × 600 mm (L × P × A),
componente único e seis faces. O arquivo abriu no SketchUp 2025; isso
não prova a execução da candidata Forma3D no Windows nem cobre móveis
complexos. O PDF de controle de uma estante com cotas explícitas continua
na rota sem IA. Próximo: build Windows isolado e prova de uma estante
completa com PDF real não preparado para um parser.
