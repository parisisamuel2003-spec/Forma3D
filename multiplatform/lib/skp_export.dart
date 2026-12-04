import 'package:openskp/openskp.dart' as skp;
import 'geometry.dart';

/// Experimental legacy SKP writer. Geometry is stored in mm; SKP uses inches.
void exportSkp(Model model, String path) {
  final b = skp.create();
  final mats = <int,dynamic>{};
  for (final p in model.pieces) {
    mats.putIfAbsent(p.color, () => b.addMaterial(
      'Material_'+p.color.toRadixString(16),
      [(p.color>>16)&255,(p.color>>8)&255,p.color&255]));
  }
  final defs = model.pieces.map((p) => b.addComponentDefinition(p.name, (def) {
    final v = p.vertices;
    for (final face in p.faces) {
      def.addFace(face.map((i) => (
        (v[i][0]-p.origin[0])/25.4,
        (v[i][1]-p.origin[1])/25.4,
        (v[i][2]-p.origin[2])/25.4
      )).toList(), material: mats[p.color]);
    }
  })).toList();
  for (var i=0;i<defs.length;i++) {
    final o=model.pieces[i].origin;
    b.addInstance(defs[i],translation:(o[0]/25.4,o[1]/25.4,o[2]/25.4));
  }
  b.save(path);
}
