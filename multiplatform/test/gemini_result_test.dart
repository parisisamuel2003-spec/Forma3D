import 'dart:convert';
import 'package:flutter_test/flutter_test.dart';
import 'package:forma3d_next/main.dart';

Map<String,dynamic> fixture()=> {
  'unit':'mm','questions':<String>[],'warnings':<String>[],
  'overall_mm':[1200,600,750],
  'pieces':[
    {'name':'Tampo','shape':'box','origin_mm':[0,0,732],'size_mm':[1200,600,18]},
    for(final x in [0,1160]) for(final y in [0,560])
      {'name':'Pe $x $y','shape':'box','origin_mm':[x,y,0],'size_mm':[40,40,732]},
  ],
};

void main(){
  test('converte resposta Gemini em cinco peças com cotas e faces DXF',(){
    final result=GeminiResult.parse(jsonEncode(fixture()));
    expect(result.questions,isEmpty);
    final model=result.model!;
    expect(model.pieces.length,5);
    expect(model.bounds,[1200.0,600.0,750.0]);
    expect(model.overlaps(),isEmpty);
    expect(model.dxf(grouped:false).split('\n').where((s)=>s=='3DFACE').length,30);
    expect(model.dxf(grouped:false),isNot(contains('3DSOLID')));
  });
  test('solicita informação sem criar geometria quando falta cota',(){
    final result=GeminiResult.parse(jsonEncode({'unit':'mm','questions':['Qual a espessura?'],'warnings':[],'overall_mm':[],'pieces':[]}));
    expect(result.model,isNull);
    expect(result.questions.single,'Qual a espessura?');
  });
  test('rejeita dimensões incompatíveis com a geometria',(){
    final data=fixture()..['overall_mm']=[1300,600,750];
    expect(()=>GeminiResult.parse(jsonEncode(data)),throwsFormatException);
  });
  test('rejeita peças com medidas negativas',(){
    final data=fixture();
    (data['pieces'] as List).first['size_mm']=[1200,600,-18];
    expect(()=>GeminiResult.parse(jsonEncode(data)),throwsFormatException);
  });
}
