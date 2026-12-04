import 'package:flutter_test/flutter_test.dart';
import '../lib/geometry.dart';
void main(){
 test('mesa redonda com base central e tampo independente',(){
   final model=Model([Piece('Tampo','cylinder',[0,0,720],[1000,1000,30]),Piece('Base central','cylinder',[400,400,0],[200,200,720])]);
   expect(model.bounds,[1000,1000,750]);expect(model.pieces.first.vertices.length,96);
   expect(model.overlaps(),isEmpty);expect(Model.parse(model.json()).pieces.length,2);
   expect('INSERT'.allMatches(model.dxf()).length,2);
   expect(model.stl(),contains('endsolid'));expect(model.obj(),contains('o p2_Base_central'));
 });
 test('mesa com quatro pés, não duas laterais',(){
   final model=Model([Piece('Tampo','box',[0,0,720],[1200,800,30]),for(var i=0;i<4;i++) Piece('Pe $i','box',[(i%2)*1100.0,(i~/2)*700.0,0],[100,100,720])]);
   expect(model.pieces.length,5);expect(model.bounds,[1200,800,750]);expect(model.overlaps(),isEmpty);
 });
 test('dimensões impossíveis e unidades inválidas são rejeitadas',(){
   expect(()=>Piece('x','box',[0,0,0],[10,0,10]),throwsFormatException);
   expect(()=>Model.parse('{"unit":"cm","pieces":[]}'),throwsFormatException);
   expect(()=>Piece('x','cylinder',[0,0,0],[10,20,10]),throwsFormatException);
 });
 test('interferência volumétrica sinalizada',(){
   final model=Model([Piece('A','box',[0,0,0],[10,10,10]),Piece('B','box',[5,5,5],[10,10,10])]);expect(model.overlaps().length,1);
 });
}
