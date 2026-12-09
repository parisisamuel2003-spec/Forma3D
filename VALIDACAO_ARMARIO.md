# Primeiro teste de montagem — armário reto

## Controle com medidas conhecidas

`qa_cabinet_first.py` gera dois PDFs fictícios com frente, planta e corte, cada peça identificada, e comparação de medidas e posições previamente esperadas. Executar `python qa_cabinet_first.py PASTA_NOVA [PDF_PUBLICO]`, criando PASTA_NOVA antes. Os exemplos não são dados de treino e não entram no aplicativo.

- Completo: oito componentes (duas laterais, base, tampo, fundo, uma prateleira e duas portas) no volume 746 × 481 × 862 mm.
- Incompleto: a prateleira tem a altura inicial, mas o limite final no eixo Z não está cotado. O reconciliador pede só a espessura; não devolve modelo sem a resposta. Com a medida confirmada, as oito peças são iguais às do controle completo.
- O SDK oficial do SketchUp reabriu os dois SKPs e conferiu as oito posições, medidas e seis faces por componente. A editabilidade foi testada deslocando instâncias em memória e desfazendo o movimento. Cinco testes adicionais cobriram falta de cota, resposta conflitante, peças sobrepostas e identificadores/eixos inválidos.
- A etapa funciona com cotas explícitas fornecidas ao reconciliador; o adaptador do gabarito lê apenas o formato controlado das tabelas. O caminho normal do aplicativo não montou o PDF fictício sem IA; o reconciliador ainda não foi ligado à interface.

## Prancha pública inédita

[CLDF, Armário Baixo AB, folha 01/08](https://www.cl.df.gov.br/documents/5665546/34138975/07%2B-%2BAnexo%2BII%2BTR.pdf/0d793c2d-ac54-14fc-0841-b786079e29dd?t=1756470626168&version=1.0#page=1). A planta dá largura e profundidade externas (800 e 525 mm); a frente e os cortes dão altura total de 740 mm; o detalhe 03 dá a profundidade/espessura da prateleira (410/18 mm) e o detalhe 02 identifica espessura do tampo (25 mm) e chanfro. São cotas-âncora, não lista de peças acabadas. Portas de correr e o tampo chanfrado não foram representados pelo reconciliador de chapas retangulares. A versão atual caiu no caminho de IA e não montou essa prancha no ensaio com IA desligada.

Próxima etapa: extrair essas âncoras da planta/frente/corte com vínculo a linhas/identificador da vista, incluindo cotas em metros e chamadas escritas em milímetros, sem considerar dimensões de detalhe como dimensão do móvel. Usar um segundo PDF real de geometria retangular sem chanfro para a primeira aceitação de montagem completa. Não trocar a instalação principal por esta prova de engenharia.

## Leitura da prancha pública AB: primeiro volume extraído

- A prancha AB desenha os números como traços, não como texto selecionável. O caminho novo localiza as linhas pelos traços nas pontas e pelas linhas auxiliares, separa planta, frente e cortes pelos títulos, e aplica OCR local apenas aos recortes dos números. O ponto decimal é verificado no próprio desenho, e a consistência de escala entre vistas só é usada para rejeitar leituras incompatíveis.
- Na folha 01, o leitor reconheceu 0,80 e 0,525 na planta, e 0,74 tanto na frente como no corte B. O corte A ficou sem leitura segura. Sem unidade escrita na camada de texto, o app solicita uma confirmação; m foi conferido para essa prancha. A interface recusou cm, bloqueou exportação de modelo técnico e salvou apenas um volume de referência. O SDK oficial do SketchUp confirmou 800 × 525 × 740 mm, com um componente editável. As outras sete folhas não produziram candidatos neste leitor; não tratar como suporte geral.
- Três testes novos passaram (marcas, unidade e divergência entre vistas), além da suíte anterior: 227 passaram e 10 foram pulados. Próximo marco: associar espessuras e linhas internas a peças reais, e levar a evidência ao motor de montagem validado no gabarito. Não confundir esse volume com o móvel completo; chanfro, prateleira, portas e ferragens não estão modelados.

## Primeira peça interna localizada na prancha AB

- Na versão de teste, o **corte A** identifica a prateleira removível e referencia o **detalhe 03**. O leitor localiza a chamada e verifica, em dois recortes OCR, a profundidade de 410 mm e a espessura de 18 mm; a nota descritiva confirma a espessura. O destaque no PDF aponta ao detalhe de origem. As demais folhas testadas não geraram candidatos de prateleira.
- A largura de corte não foi determinada pelo desenho nesse fluxo. O app deixa a exportação da peça desabilitada e pergunta pela largura da prateleira, não pelo vão. O ensaio usou uma largura **fictícia/manualmente informada de 744 mm** só para testar a exportação. O SDK oficial do SketchUp confirmou 744 × 410 × 18 mm em um componente de referência. A posição de instalação e as folgas são desconhecidas; não é um modelo de fabricação ou de montagem.
- Suíte da cópia: 233 passaram e 10 foram pulados (243). Próximo: associar uma vista que cota a largura da própria prateleira e recuperar posição/recuo sem usar sobra de vão; aplicar o vínculo a outras peças.

## Face inferior da prateleira no móvel real

- Cortes A e B da folha CLDF AB confirmaram o mesmo vão inferior de 302 mm, junto à borda inferior da prateleira. Do datum inferior do armário, soma-se a base de 60 mm cotada no corte A e o fechamento inferior de 18 mm da especificação: 380 mm até a face inferior. A espessura de 18 mm põe a face superior a 398 mm. O programa não converte distância em pixels em cota: usa as linhas para conferir o encaixe e rejeitar erros de OCR e números incompatíveis.
- A interface só mostra essa altura depois da confirmação de unidade. Continua pedindo a largura do painel; o SKP avulso nunca é reposicionado com os demais eixos desconhecidos. Não dizer que montou o armário, confirmou a largura real ou inferiu a posição em planta. O próximo teste é o vínculo da frente e do fundo às bordas da planta, mantendo a largura do vão separada da largura de corte.
- Prova de interface com a mesma folha original, leitura local e bloqueio de fabricação. Nesta suíte 236 passaram e 10 foram pulados (246); testadas divergência entre cortes, unidade incompatível e falta de linhas da própria prateleira.

## Exportação de revisão com a origem em planta preservada

- Ao selecionar a prateleira, a largura precisa ser confirmada primeiro. Quando Z já foi comprovado pelos dois cortes, **Informar posição em planta** pede só as duas distâncias que faltam, medidas da lateral esquerda externa e da frente externa do armário. Sem esses dados, ainda é possível salvar a chapa avulsa para revisão, mas não exportar como posicionada. Recusar valor vazio, negativo e posição que ultrapasse o volume externo; isso não prova o encaixe ou as interferências internas.
- O atalho de revisão gera exclusivamente a prateleira editável. O exportador comum antes zerava a origem das peças avulsas; a rota de revisão preserva XYZ sem modificar essa convenção nos outros fluxos, e ajusta a câmera ao componente. Alterar a largura apaga a posição anteriormente confirmada. Um recuo inválido não substitui a posição válida.
- Teste local com a prancha original: largura de 744 mm e posição X=28 e Y=65 mm foram **entradas fictícias** do ensaio; Z=380 mm veio do desenho. O SDK do SketchUp confirmou dimensões 744 × 410 × 18 mm e origem 28, 65, 380 mm num único componente editável. Dos 250 testes no Dell, 240 passaram e 10 foram pulados. Não é reconstrução automática das três entradas de teste nem montagem completa do armário.

## Duas portas de correr identificadas como peças

- Na folha AB da CLDF, a nota escrita define duas portas de correr. Na frente existe uma única linha de cota de altura que termina nas bordas do painel dividido pela emenda central: 637 mm. A chamada DET. 04 leva à nota com largura individual 400 mm e espessura 18 mm; ambas foram lidas no detalhe em duas resoluções, sem usar a abertura, o transpasse nem dividir largura por dois.
- A cópia lista duas chapas independentes. Pelo fluxo de importação e exportação com confirmação de unidade, os dois SKPs foram abertos no SDK oficial do SketchUp com um componente editável de 400 × 18 × 637 mm cada. Sem posição nos trilhos, puxadores, furação ou montagem. As outras sete folhas do mesmo PDF não geraram candidatos por essa rota.
- 243 testes passaram, 10 pulados (253 total). Próximo objetivo: identificar e confirmar os planos dos trilhos e os recuos laterais; depois tentar o mesmo método numa segunda prancha, sem forçar as cotas do caso AB.

## Manual Esmeralda — tabela vetorial codificada (09/12)

- [Manual público, página 2](https://product-hub-prd.madeiramadeira.com.br/958259/documents/897b5684-f521-4ab8-bb63-7bf64c1f8d0d244796873217286676413034.pdf#page=2). PDF original não incluído no repositório.
- O leitor desativa espaços sintéticos do extrator sem juntar células, exige tabela pautada, cabeçalhos, códigos consecutivos e dimensões/material/quantidade alinhados. 31 linhas conferidas; as outras três páginas não foram aceitas como lista. Remover uma cota de uma linha invalida a tabela completa.
- A página não declara a unidade da tabela. A interface pede confirmação de milímetros; sem confirmar, não gera chapa. Após confirmação, cada linha tem foco na própria cota, quantidade informativa e exportação isolada de uma chapa; sem montagem, recortes, furação ou multiplicação por quantidade. Três SKPs reabertos pela API oficial do SketchUp: 1972 × 450 × 12, 520 × 400 × 2,5 e 733 × 425 × 15 mm, cada um com um componente editável.
- 243 testes automatizados passaram, 10 ignorados, além do teste da interface e da verificação nativa dos arquivos. Próximo alvo: relacionar código da lista e vistas de montagem para obter orientação e posição com evidência, sem estimar a escala.

## Gaveteiro com vistas em páginas do mesmo PDF (09/12)

- A abertura associa automaticamente legenda, frente e corte quando as páginas têm o mesmo identificador explícito, origem declarada e anotações estruturadas por peça. Documento de controle de três páginas: duas frentes e uma divisória exportadas juntas em um SKP de revisão. Origem declarada preservada; a API oficial do SketchUp confirmou dimensões, posições e editabilidade dos três componentes.
- Validação independente: 10 PDFs sintéticos (um positivo com quatro peças confirmado também no SDK, nove negativos rejeitados); 247 testes automatizados passaram, 10 pulados. O PDF de trabalho mantém os cinco móveis reconhecidos e os seis trechos de referência, sem passar a gerar peças não cotadas.
- A [prancha pública GAV da CLDF, pág. 3](https://www.cl.df.gov.br/documents/5665546/28875887/Desenho%2BT%C3%A9cnico%2BMobiliario_permanente_final%2B-%2BANEXO%2BII%2Bdo%2BTR.pdf/48c29ca0-94d7-17c1-eab1-a83b1513cbbe?t=1701868507446&version=1.1#page=3) ainda não monta: as cotas estão graficamente nas vistas e não nas anotações que esta rota aceita. Próximo: associar setas e linhas de cotas a frentes e cortes vetoriais (sem estimar valores pela escala), começando por este desenho. Não é exportação para fabricação.

## Cotas gráficas das frentes do gaveteiro público GAV (09/12)

- [Prancha original da CLDF, página 3](https://www.cl.df.gov.br/documents/5665546/28875887/Desenho%2BT%C3%A9cnico%2BMobiliario_permanente_final%2B-%2BANEXO%2BII%2Bdo%2BTR.pdf/48c29ca0-94d7-17c1-eab1-a83b1513cbbe?t=1701868507446&version=1.1#page=3). Leitura local em escala múltipla das cotas impressas: três intervalos alinhados às juntas nas vistas frontal e lateral, altura 153 mm. Espessura 25 mm pela nota que descreve as frentes. Não usa escala do desenho para inventar dimensões.
- A largura de 405 mm é do volume, e 340/315 mm pertencem à caixa metálica. Não tomar nenhuma por largura da frente. Não atribuir posição/recuo sem evidência. A interface trava o SKP até informar separadamente a largura da frente selecionada; cancelar ou informar valor inválido não libera. Só exporta chapa isolada de revisão, com origem da largura identificada, sem montagem ou fabricação.
- Teste no Dell: três larguras fictícias informadas separadamente (390/395/400); três SKPs reabertos na API oficial SketchUp como um componente editável por arquivo, com espessura 25 e altura 153. Não são medidas observadas no documento.

## 09/12 (MS), 8h30 — manual completo e segunda prancha ortográfica

- [AZ-2020, Tecno Mobili, p. 5](https://cdn2.madeiramadeira.com.br/atributo/tecno-mobili/1274018-az-2020.pdf#page=5): o PDF inteiro abre na única página com tabela comprovada. OCR local verifica cabeçalhos e unidade em escalas independentes; as medidas e os códigos vêm da camada de texto em posições de célula verificadas. Doze linhas cotejadas com a tabela por QA independente.
- Frente 82012 (562 × 185 × 15 mm, quantidade 2) e fundo 421010 (520 × 306 × 3 mm, quantidade 2) continuam separados apesar do mesmo nº 07. Dois SKPs de revisão reabertos com componente editável e dimensões validadas no SDK. Remover uma cota ou rotacionar é rejeitado. A vista explodida tem opções de montagem e não define as posições finais com segurança. Não representa furação, rasgos ou encaixe.
- [Hera, p. 6](https://product-hub-prd.madeiramadeira.com.br/861018/documents/a0ca2eb8-8b4f-4802-a838-13a75f2487a6manualdemontagemcomodahera.pdf#page=6): negativo; tabela sem texto nativo e frente com cava curva e rasgos, logo não tratar um retângulo como peça final.
- [CREA-PR, p. 17](https://www.crea-pr.org.br/ws/wp-content/uploads/2023/10/Anexo-B-Projeto-Arquitetonico.pdf#page=17): `qa_native_tick_dimension_probe.py` é só um QA com recortes reproduzíveis, não está ligado à interface. Achou rótulos nativos em trilhos pretos inclinados nos extremos: na frente 0,09/0,12/0,12/0,29; no corte 0,08/0,11/0,11/0,27. Medem entidades diferentes e não podem ser cruzados como a mesma peça. Prioridade seguinte: usar cabeçalhos/linhas auxiliares para identificar cada vista e os extremos da própria chapa, antes de aplicar as restrições de posição. Não derivar valores pela escala.

## 09/12 (MS), 9h — cotas gráficas da frente e do corte, sem cruzar peças

- [CREA-PR, p. 17](https://www.crea-pr.org.br/ws/wp-content/uploads/2023/10/Anexo-B-Projeto-Arquitetonico.pdf#page=17): a candidata delimita as vistas pelos títulos nativos e associa os números impressos aos intervalos verticais marcados pelas linhas de chamada. A frente mostra 0,09 / 0,12 / 0,12 / 0,29; o corte mostra 0,08 / 0,11 / 0,11 / 0,27. O texto fica separado por vista e o app destaca a cadeia de origem. Não calcula cotas pela escala.
- A largura 0,56 representa o vão, não a largura individual confirmada; 0,60 é externa. O detalhe do puxador não comprova uma chapa retangular de espessura uniforme. Nenhuma peça, posição de montagem ou SKP é liberada com esse diagnóstico. O app conserva a notação impressa e não infere unidade de nota distante.
- Controle externo [Gaveteiro Maca de Nonoai, p. 10](https://www.nonoai.rs.gov.br/attachments/article/2687/Projeto%20Detalhamento%20Interiores%20UBS%20Nonoai.pdf#page=10): o leitor novo não capturou cotas, como esperado. Lá as cotas estão em vermelho com pontos e a largura externa escrita 54 não equivale à cota interna da gaveta, 45. É um caso ainda não suportado, não prova de cobertura geral.
- Próximo candidato positivo: [CIN23019 do CINCATARINA, p. 137](https://www.cincatarina.sc.gov.br/cms/upload-images/documentos/6875_1.pdf#page=137), com duas frentes 480 × 125 × 20 mm e uma 480 × 320 × 20 mm especificadas. Comparar medidas impressas e quantidades com vistas, sem presumir a posição ou os recortes de cada peça. Guardar PDFs públicos de QA no disco, sem anexar materiais de projeto ao código.
- A primeira candidata passou 247 testes automatizados (10 foram pulados), além da prova de interface. Nesta revisão, cinco controles independentes recusaram a nova leitura, incluindo corte de outro móvel, folha girada, folha sem frente, frente sem corte e Nonoai p.10.

### Preparação do próximo teste

- No Dell, `benchmark-0900-ortograficas/CIN23019-orig-133-137.pdf` reúne as páginas físicas 133–137 do edital público, sem rasterizar. As duas primeiras trazem a especificação (a segunda é continuação e não repete o código); a terceira tem quatro vistas e a quinta, peças avulsas. O original tem 187 páginas; não testar por projeção na folha inteira quando o trecho de cinco páginas é suficiente.
- Na vista frontal (p. 135), alturas impressas 12,5/12,5/32 cm coincidem com as especificações das três frentes. A vista frontal interna mede caixas de 9,5/9,5/12 cm. O corpo tem 62 cm e a vista lateral indica 68 cm incluindo os rodízios de 6 cm. Não usar a cota externa de 50 cm como largura das frentes nem assumir a centralização. A modelagem da geometria curva do tampo, cavidades e ferragens requer validação adicional.

- A leitura da folha inteira passou, mas recortes recompostos de vistas ainda não seguem a mesma rota na interface; não foram incluídos. Nesta rodada, a versão principal e o atalho AZ ficaram intactos, sem empacotar um executável novo.

## 09/12 (MS), 9h30 — ficha, detalhe e vista concordam nas frentes CIN23019

- [Edital do CINCATARINA, páginas 133–137](https://www.cincatarina.sc.gov.br/cms/upload-images/documentos/6875_1.pdf#page=133): a ficha declara dois tamanhos e o detalhe reconfirma os pares de cotas, espessuras e quantidades. A vista frontal externa confirma as alturas e suas quantidades sem pegar a altura das caixas da vista interna. A rota usa o identificador impresso para limitar o conjunto e não calcula medidas pela escala.
- Duas frentes brutas de 480 × 125 × 20 mm e uma de 480 × 320 × 20 mm. São duas geometrias avulsas, não três frentes montadas. A cota de 500 mm é externa e não foi reutilizada na chapa. Mesmo com alturas Z nominais no desenho, não se comprovaram X e Y das frentes; não inferir encaixe, arredondamento, ferragem ou furação.
- Na prova independente em Dell, o recorte original de cinco páginas abriu sozinho na página 2; o edital de 187 páginas leu com seleção explícita da página 134. Ao juntar dois projetos em oito páginas, somente o CIN23019 serviu como positivo. CIN23014 (p. 151–153) tem outros traços cotados e continuou sem exportação nesse caminho. Isso é uma limitação, não um caso positivo. Onze controles alterando ficha, vista, detalhe, unidade, identidade ou presença das vistas mostraram diagnóstico sem geometria (sem recorrer à IA), inclusive em reteste independente. A variante CIN23014 também mostra diagnóstico. A prova extra adulterando a quantidade bloqueou exportação.

- Na interface, escolha cada um dos dois tipos e salve a chapa de revisão. Os dois SKPs reabriram no SDK do SketchUp com um componente editável e seis faces cada, nas dimensões X×P×Z 480 × 20 × 125 e 480 × 20 × 320 mm. A quantidade 2/1 é informada na interface; não duplicar nem posicionar o componente. O fluxo de exportação como modelo técnico foi recusado.
- Suíte geral: 247 passaram e 10 foram pulados. Mantida a edição estável 0.6.15; qualquer novo executável atua somente no atalho de testes isolado.

### Avaliação da IA no Forma3D

- Samuel relatou bom resultado e velocidade com o Gemini na experiência do Lucas, mas preocupação com custo. Modelo e consumo da chamada não verificados. Configuração examinada do Forma3D: Qwen 3.5 9B local. A evidência antiga de pressão de RAM é do Dell de 8 GB.
- Comparar, no mesmo conjunto autorizado e com cotas anotadas, Qwen 3.5 9B, Gemma 4 12B num computador de 16 GB e, se houver máquina adequada, Qwen 3.6 27B em 32 GB ou GPU com memória suficiente. Medir cotas corretas por peça, cotas inventadas, perguntas desnecessárias, tempo e RAM pico. Fazer primeiro uma prova de adaptação local de imagem/esquema; não tirar conclusão de benchmark genérico. O Gemini é referência comparativa e opção de último recurso, não envio automático do documento inteiro. Não enviar material de trabalho a serviço externo sem autorização específica e não fazer chamadas pagas sem escopo.

## 09/12 (MS), 10h — alturas nominais das frentes a partir da base do corpo

- No [CIN23019, p. 135](https://www.cincatarina.sc.gov.br/cms/upload-images/documentos/6875_1.pdf#page=135), a cadeia externa é 25 + 10 + 125 + 125 + 320 + 15 = 620 mm, do topo para baixo. A altura total está ligada aos contornos do corpo, não ao chão nem à cota separada de 60 mm dos rodízios. As guias ligam os intervalos às bordas visíveis das três frentes. Os vetores servem para associar ou rejeitar rótulos, não para calcular medidas pela escala.
- Valores nominais das bordas inferiores a partir da face inferior do corpo (baixo para cima): 15 mm da frente de 320 mm; 335 e 460 mm das duas frentes de 125 mm. Na interface, os valores são informativos; não há confirmação lateral (X), de recuo (Y), de folga ou de montagem. Os SKPs de revisão continuam avulsos com origem zero.
- Seis controles alteraram 1,5 inferior, 62 do corpo, 1 superior, 2,5 do tampo, borda desenhada e ordem de alturas. Nenhum exibiu Z. Em cinco controles, os tamanhos independentes das chapas sobreviveram; na troca de alturas, houve conflito com a própria vista e a prévia de chapa também foi bloqueada.

- Prova independente pela interface: dois grupos de chapas aparecem com suas alturas nominais (335/460 e 15 mm). No controle 62→63 não se mostra Z. Em ambos, tentar exportar como modelo técnico não abriu diálogo, e o modelo avulso manteve a origem [0,0,0]. Não houve novo executável nem alteração do atalho de teste das 9h30.
- Suíte geral: 247 passaram e 10 foram pulados. No teste dedicado, também foram recusados a rotação da folha e a supressão da cota inferior, sem inventar posição.

- Referências de controle independentes: [HFA AR21](https://www.gov.br/hfa/pt-br/arquivos-para-organizar/12HFA_CR_ARQ_MAR_R00_03.pdf/@@display-file/file) tem dois módulos baixos de alturas distintas. O recuo de 5 cm é explicitamente da base, não da frente da gaveta. [JYSK LIMFJORDEN, p. 2](https://cdn2.jysk.com/ttr/ai/4807339.pdf#page=2) tem uma seta de associação e cotas internas, mas não três posições verticais individuais comprovadas. Ambos foram baixados e verificados; não usar esses desenhos como positivos de montagem. No HFA, conferir também a rotação declarada da página na importação.

- Para o próximo passo de X/Y, [Dempsey ND-TFSV-22](https://www.van-vliet.org/dempseywoodworking/images/nightstand-dresser-drawing22.pdf) declara recuo como intervalo em polegadas (3/32 a 1/8), não como valor exato. Arquivo já separado na pasta local de testes. Não substituir intervalo por centro nem presumir que recuo de base vale para todas as frentes. Se faltarem ambos, pedir somente a posição lateral e o recuo a partir das faces de referência, separados da leitura nominal de Z.

- Uma futura montagem de revisão só deve aceitar posição comum quando quiser usar explicitamente o mesmo recuo/alinhamento para todas as frentes; o lado esquerdo e o plano frontal escolhidos precisam ser declarados. Valide a dimensão externa e evite sobreposição, sem interpretar ausência de folga desenhada como folga de fabricação.

## 09/12 (MS), 11h — a referência do recuo muda o significado da cota

- Controle inédito: [Projeto arquitetônico de Aripuanã, p. 20](https://www.aripuana.mt.gov.br/public/files/publicacoes/proj-arquitetonico.pdf#page=20), vistas B.I 02. Na frente, o vão ocupado pelo conjunto das quatro gavetas está cotado como 45, seguido por duas portas com 52 cada. O corte B.I 02 traz uma cota 3 entre a borda do tampo e a face frontal e outra cota 7 entre essa face e a base de alvenaria. Valores na notação impressa, conferidos pelas linhas de chamada; não inferir unidade, largura de corte, folga ou origem lateral individual neste teste. Quatro intervalos nominais de 17 não fecham o total 70; não distribuir a sobra entre peças.
- Os leitores nativos de cadeia vertical e de ficha/detalhe da candidata `7aceb5e0c980c3b20fa7ba6bd0e83fe8ed5eccbb` não geraram peças na folha de Aripuanã, nem no controle Nonoai M03 p. 10. O controle CREA-PR p. 17 ainda separou as duas cadeias de quatro cotas. Teste direto dos leitores em Linux, não da interface nem do SketchUp; nenhum SKP novo e nenhum executável alterado.
- Próximo: usar o código B.I 02 para isolar frente e corte do mesmo móvel e distinguir a borda do tampo, a face frontal e a base no vínculo de cotas. Não confundir 45 de ocupação visual com largura de peça, ou 3 e 7 com o mesmo recuo. Use esta folha como controle de planos de referência antes de liberar posições X/Y na montagem.

## 09/12 (MS), 11h30 — pareamento por legenda do mesmo móvel

- Em módulo isolado `native_view_pairs.py`, a página 20 de Aripuanã pareou somente a frente e o corte transversal B.I 02 por código nativo. As vistas múltiplas B.I 04 e B.I 05 ficaram sem par; o leitor não escolhe um corte por proximidade nem confunde os números de vista com cotas. As coordenadas retornadas enquadram a legenda, não toda a vista.
- Oito testes passaram, incluindo a página real com `FORMA3D_QA_ARIPUANA` apontando para o PDF. Controles externos adicionais Nonoai p. 10, CREA-PR p. 17 e CIN23019 p. 135 não ganharam pares indevidos nessa rota. Os leitores antigos permanecem intactos.
- Sem integração à interface, sem leitura de cotas ou SKP nesta etapa. Próximo: vincular as linhas de chamada às faces do tampo, frente e base somente dentro das vistas identificadas, com um controle que troca os códigos. Nada instalado no Dell.

## 09/12 (MS), 12h — leitura de duas linhas de cota horizontais por pontos

- `native_dimension_lines.py` liga cada rótulo numérico original à sua própria linha horizontal vermelha com dois pontos circulares, trecho entre os pontos e duas guias. Controle com texto 23,5 sobre vão de 80 pontos ilustra que a coordenada não vira medida. Texto concorrente, ponto isolado, guia faltando, traços pretos e linha cortada pela região recusam atribuição.
- Corte B.I 02, página 20 do [PDF público de Aripuanã](https://www.aripuana.mt.gov.br/public/files/publicacoes/proj-arquitetonico.pdf#page=20): recorte de revisão conferido em coordenadas PDF `(1130, 1220, 1210, 1368)`. O leitor retornou os rótulos 3 e 7 em linhas separadas; as duas linhas encontram aproximadamente o mesmo plano frontal em alturas diferentes. Sem interpretar unidade, converter pela escala ou nomear os planos automaticamente.
- `FORMA3D_QA_ARIPUANA=/caminho/aripuana.pdf python -m unittest -v test_native_dimension_lines test_native_view_pairs`: 15 passaram, incluindo página real nos dois testes. Módulo isolado, sem alteração da interface, SKP ou instalação. Próximo: gerar região a partir da vista confirmada, seguir as guias até os contornos e só então distinguir automaticamente a face referenciada; não ativar sem controles de falsos positivos.

## 09/12 (MS), 12h30 — vínculo das guias aos contornos no corte

- `native_dimension_contours.py` exige duas guias de origem já associadas a pontos e a cota impressa. Cada guia precisa de um único X de traço vertical neutro junto à sua extremidade, com tolerância de leitura em unidades do PDF baseada no raio do próprio ponto, não na escala do desenho. Recusa contorno ausente, colorido, distante, dois candidatos próximos, guia concorrente e evidência de outra região.
- No recorte manual do corte B.I 02, Aripuanã p. 20, a cota 3 liga os traços 1164,65/1168,90 e a cota 7 liga 1168,90/1178,83 (posições no PDF, não dimensões do móvel). A inspeção do desenho confirma borda do tampo, face frontal e base de alvenaria, nessa ordem. O código identifica os traços e comprova a face compartilhada, mas não atribui automaticamente os nomes, unidades, largura ou origem lateral das peças. Não gera montagem.
- `FORMA3D_QA_ARIPUANA=/caminho/aripuana.pdf python -m unittest -v test_native_dimension_contours test_native_dimension_lines test_native_view_pairs`: 23 passaram. Testado em módulo isolado, sem interface ou exportação. Próxima etapa: validar outra prancha com as mesmas convenções e selecionar a região automaticamente sem atravessar legendas; evitar duas extrações vetoriais caras na mesma folha. Dell e atalho intocados.

## 09/12 (MS), 13h — localização automática do corte na página inteira

- `native_section_review.py` usa o par frente+corte do mesmo código e delimita, para revisão, uma região pela linha anterior e legendas vizinhas. Sem vizinhos que delimitam a região ou sem código coincidente, não lê os vetores. As rotinas reutilizam uma única chamada vetorial. Isso é um recorte de evidência, não classificação da geometria nem uma garantia de que qualquer disposição de vista separe corretamente as peças.
- No PDF público de Aripuanã p.20, passou da folha inteira ao corte B.I 02 e recuperou somente as cotas impressas 3 e 7 com três contornos, sem coordenadas manuais. Controle no PDF público de Nonoai M03, p.10: não juntou vistas sem o código comum. O sintético com cota 99 na coluna vizinha não a emprestou ao corte; trocar o código também recusou a leitura.
- `FORMA3D_QA_ARIPUANA=/caminho/aripuana.pdf FORMA3D_QA_NONOAI=/caminho/nonoai.pdf python -m unittest -v` para os quatro módulos isolados: 29 aprovados. Sem teste na interface, sem exportação e sem instalação. Próximo: provar em uma segunda prancha real positiva, ou mostrar a leitura como revisão limitada na interface, sem nomear faces automaticamente nem gerar o móvel.

## 09/12 (MS), 13h30 — evidência chega à lista de revisão do app

- `vision.load_reference` mantém as rotas anteriores de geometria/catálogos/contornos à frente e só tenta a inspeção das seções se não houver outro resultado. Os itens retornam como diagnóstico com destaque normalizado, sem prévia, peças ou unidade confirmada. Sem exportação de modelo ou referência a partir desse diagnóstico.
- Teste pelo código que a interface usa: importação do PDF inteiro de Aripuanã na página 20 e `analyze` retornaram só o cartão B.I 02 com 3 / 7. A prova de lógica de `App.export`, mesmo com a caixa de confirmação marcada, recusou gerar arquivo antes de abrir o seletor de pasta. Nonoai M03 continuou sem diagnóstico novo. Bateria focada: 31 passaram. Não foi um teste da janela real; não houve novo executável, instalação ou SKP.
- Próximo: testar clique e bloqueio na janela do Windows com OCR instalado e validar uma segunda prancha positiva fora do desenho de Aripuanã, antes de atualizar o atalho do Dell.

## 09/12 (MS), 14h — teste com OCR disponível e controle inédito

- A candidata repetiu em Linux os dois testes pelo importador com dados de OCR em português e inglês presentes. Aripuanã p.20 manteve o cartão 3 / 7 sem peças e não abriu o seletor de exportação; Nonoai p.10 não ganhou vínculo indevido. Foram duas aprovações, sem teste visual desta vez.
- Controle inédito [ICESP, anexo de marcenaria, p.1](https://editais.icesp.org.br/uploads/34%20086%20-%20Desenhos%20%28%20ANEXO%20II%29.pdf#page=1): importou, sem leitura nova de seção. O PDF declara rotação 270°, ainda recusada pela rota experimental, e as vistas repetem legendas genéricas; não é caso positivo e não autoriza juntar cotas apenas por proximidade após girar.
- Dell online em modo somente leitura. Confirmei a presença dos dois arquivos de OCR no pacote de teste e o hash do executável CIN, que não mudou. Não abri a candidata nem alterei arquivos no Windows. A prova de janela real e outra prancha positiva seguem pendentes; não substituir o atalho até passar.

## 09/12 14h30 (MS): segunda prancha real, controle de cotas conflitantes

- [Porto Esperidião, p. 73, folha 8a/8](https://transparencia.camaraportoesperidiao.mt.gov.br/fotos_licitacao/2.pdf#page=73), armário inferior: a isométrica chama o recuo da base de 3 cm e a frente aberta separa margem esquerda de 0,03, vão de 0,91, divisória de 0,02, vão de 0,46 e margem direita de 0,03. São as inscrições do PDF, não medição por escala. Não tratar a cadeia como largura de cada frente de gaveta. A frente e a lateral mostram 0,78 de altura; o corte imprime 0,79. Não aceitar uma cota compartilhada nem atribuir a diferença a folgas ou tolerâncias sem confirmação.
- O leitor nativo recusou parear as duas frontais (porta aberta/fechada) com o corte, que não têm o mesmo código nas legendas. Importação da página original não criou diagnóstico vinculado: teste optativo `FORMA3D_QA_PORTO` em `test_section_review_import.py`; SHA-256 do PDF público `1eeedc5a5647d736b4922f41234548d10fdc0f18f8a84fc7014512b3179a7d7c`. Suíte focada: **32 passaram**, incluindo positivo Aripuanã e controle Nonoai. A análise visual completa não foi validada, pois o Ollama não estava rodando no ambiente Linux. Sem SKP nesta rodada, sem build e sem mudança no Dell.
- Próximo: localizar caso positivo com frente e corte identificáveis e alturas concordantes ou validar a janela da candidata em ambiente Windows autorizado. Preservar a recusa quando as cotas conflitam; a regressão atual testa pareamento, não detecção automática de 0,78 × 0,79.

## 09/12 15h (MS): frente e cortes nomeados em pranchas novas

- [Gramado, projeto de loja, pp. 76–77](https://gramadotur.rs.gov.br/wp-content/uploads/2022/02/Anexo-08-%E2%80%93-Plantas-Baixas-%E2%80%93-Loja-F%C3%ADsica.pdf#page=76): nas duas folhas a vista frontal da estante e os cortes AA, BB e CC trazem o código `DET_03-A`. A frente e o corte AA imprimem 235 na p. 76 e 225 na p. 77; conferência no desenho, não leitura automatizada dessas cotas. O código repetido não é um identificador global. SHA-256 do PDF público: `b1a331cf046d1f86f896291528771f5bd4cde332968785dc94ea39b9df56970c`.
- `native_named_sections.py` agrupa apenas legendas explícitas na própria página, conserva o índice da folha e devolve os limites das legendas após a rotação 270°. Não escolhe o plano nem mistura cortes: AA, BB e CC continuam distintos. Recusa repetição do mesmo corte, frentes alternativas, código sem par e casos sem códigos como Porto. 40 testes focados passaram; os oito do protótipo também foram retestados com o índice explícito da folha. O módulo é separado do fluxo do app. Ainda não vincula flechas a planos, não lê as cotas dessas folhas e não libera SKP. Sem alteração do Dell.
- Próximo passo: usar o corte AA e a frente da p. 76 como referência positiva para comparar a altura explícita, sem tomar o código da folha seguinte como evidência.

## 09/12 15h30 (MS): leitura local das cotas verticais desenhadas

- No [PDF de Gramado, pp. 76–77](https://gramadotur.rs.gov.br/wp-content/uploads/2022/02/Anexo-08-%E2%80%93-Plantas-Baixas-%E2%80%93-Loja-F%C3%ADsica.pdf#page=76), 235 e 225 não são itens de texto do PDF; os dígitos são desenhados. Selecionamos manualmente as duas colunas de altura (frente e corte AA) de cada folha. A função nova encontra uma única linha vertical com duas marcas diagonais e travessas, recorta junto à linha e faz leituras OCR locais em configurações distintas. Só retorna o rótulo para revisão com concordância exata; não converte unidade nem usa o comprimento do traço para medir a peça.
- Resultados automáticos após escolher as colunas: p. 76, frente 235 e AA 235; p. 77, frente 225 e AA 225. O teste também confere que cruzar a frente da primeira folha com o AA da segunda não seria concordante. A recusa do leitor por marca ausente, recorte parcial ou discordância do OCR foi coberta. Suíte focada: 45 testes passaram.
- `native_vertical_review.py` é protótipo separado da interface e do exportador. Falta achar as colunas de altura sem seleção manual, provando onde as travessas chegam no desenho; nova leitura não cria peças nem SKP. Sem mudanças no Dell.
