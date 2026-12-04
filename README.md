# Forma3D — Windows offline (desenvolvimento)

Aplicativo de modelagem paramétrica de móveis a partir de imagens, PDF e medidas. Português brasileiro. Alvo: Windows x64, 8 GB RAM e CPU sem GPU dedicada.

## Estado
- Interface e motor de modelagem recuperados da versão 0.1.
- SKP via OpenSKP, DXF 2D/3D, STL, PDF de seis vistas e CSV de peças.
- IA visual Qwen3-VL 2B via Ollama portátil; o programa compilado inicia o motor incorporado em loopback e não faz download de modelos em uso.
- O instalador único é uma meta em validação, ainda não um binário testado.
- OCR separado, ferragens, rodízios, armários em U e móveis mistos não implementados.
- Modelagem de um móvel reto por análise. Confirme dimensões e hipóteses antes da exportação; não é projeto executivo validado.

## Compilação
No Windows com Python 3.12 e Inno Setup 6.5.2 ou superior, execute build_offline.ps1. Somente a compilação exige internet. O instalador gerado, se a compilação passar, estará em output/Forma3D_Offline.exe. O script testa a geometria, geração SKP e uma chamada real da IA antes de empacotar.

No GitHub, Actions > Forma3D Windows > Run workflow. Por padrão roda apenas testes de código e SKP. Se selecionar build_offline, baixa a IA, compila o instalador e tenta disponibilizá-lo se upload_installer também estiver selecionado. O upload pode exceder a franquia do GitHub privado; não habilite sem verificar armazenamento e cobrança. Nenhum projeto ou foto corporativa é incluído neste repositório.

## Limites
A IA pode interpretar cotas incorretamente; não deve inferir dimensões invisíveis como se fossem reais. SKP moderno pode exibir polegadas como unidade padrão, mas as cotas gerais são escritas em cm. DXF 3D contém malhas, não sólidos ACIS. A geração SKP não comprova abertura no SketchUp Web. RAM e velocidade ainda a validar em computador real. O instalador não possui assinatura digital. Verifique permissões corporativas e licenças de dependências (em especial PyMuPDF/AGPL e Inno Setup) antes de distribuição comercial.
