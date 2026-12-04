# Forma3D — Windows local (prévia 0.4)

Importe uma imagem ou página de PDF cotado e clique em Gerar 3D com IA local. Instruções adicionais são opcionais. A Qwen3.5 4B Q4 propõe peças individuais em milímetros; o motor valida dimensões e apresenta dúvidas antes de gerar. Confira a geometria e marque a confirmação para exportar SKP ou DXF faces.

## Distribuição
- Forma3D-Windows-Portable: extraia o ZIP inteiro e execute Forma3D.exe. Na primeira análise, com sua autorização, baixa Ollama e Qwen3.5 4B automaticamente para LocalAppData/Forma3D/local-ai. Requer internet e vários GB livres apenas na preparação. Depois funciona localmente, sem enviar desenhos a APIs externas.
- Forma3D_Offline.exe: instalador completo gerado com build_offline.ps1 no Windows. Inclui motor e modelo; não baixa IA no uso. O workflow manual só envia o instalador grande se upload_installer for habilitado explicitamente, após conferir franquia.
- Windows x64; 8 GB RAM é alvo experimental, 16 GB recomendados. Velocidade em CPU e uso de memória precisam ser medidos em máquina real.

## Limites
Caixas alinhadas aos eixos e cilindros verticais; não suporta recortes, furos, peças inclinadas, curvas livres, ferragens nem perfis vazados. Cotas ilegíveis ou faltantes exigem esclarecimento. Validação matemática não prova que a IA leu o desenho corretamente. SKP e DXF são geometria editável, não projeto executivo certificado. Não há OCR separado; texto de PDFs é extraído localmente. A abertura em SketchUp real e precisão visual precisam de testes. Binários sem assinatura digital.

## Desenvolvimento
Python 3.12, pip install -r requirements.txt openskp==1.8.0. Rode python -m unittest -v test_engine. O app em código-fonte usa Ollama local em 127.0.0.1:11434 se não houver motor empacotado. Use qwen3.5:4b-q4_K_M. O workflow Windows compila o portátil após os testes e mantém o instalador completo como opção manual.
