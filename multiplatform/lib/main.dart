import 'dart:io';
import 'dart:convert';
import 'dart:async';
import 'dart:math' as math;
import 'package:flutter/material.dart';
import 'package:image_picker/image_picker.dart';
import 'package:file_picker/file_picker.dart';
import 'package:path_provider/path_provider.dart';
import 'package:share_plus/share_plus.dart';
import 'geometry.dart';
import 'skp_export.dart';

void main()=>runApp(MaterialApp(debugShowCheckedModeBanner:false,title:'Forma3D',theme:ThemeData(useMaterial3:true,colorSchemeSeed:const Color(0xff234b72)),home:const Studio()));
class Studio extends StatefulWidget{
  const Studio({super.key});
  @override State<Studio> createState()=>_StudioState();
}
class _StudioState extends State<Studio>{
  File? photo; bool busy=false; List<Piece> pieces=[]; double yaw=.65,pitch=.45;
  final references=<File>[];
  final accessCode=TextEditingController();
  final instructions=TextEditingController();
  List<String> questions=[], warnings=[];
  String status='Importe o desenho cotado e gere o modelo com Gemini.';
  @override void dispose(){accessCode.dispose();instructions.dispose();super.dispose();}
  void notice(String text){if(mounted)setState(()=>status=text);}
  Future<void> capture(ImageSource source) async{
    try{
      final f=await ImagePicker().pickImage(source:source);
      if(f==null||!mounted)return;
      setState((){photo=File(f.path);references.add(photo!);questions=[];warnings=[];status='Referência adicionada. Gere o modelo quando estiver pronto.';});
    }catch(e){notice('Falha ao importar imagem: $e');}
  }
  Future<void> importReferences() async{
    try{
      final result=await FilePicker.platform.pickFiles(type:FileType.custom,allowedExtensions:['jpg','jpeg','png','webp','pdf'],allowMultiple:true);
      if(result==null||!mounted)return;
      final files=result.files.where((f)=>f.path!=null).map((f)=>File(f.path!)).toList();
      setState((){references.addAll(files);questions=[];warnings=[];status='Referências adicionadas.';});
    }catch(e){notice('Falha ao importar arquivos: $e');}
  }
  Future<void> generate() async{
    if(busy||references.isEmpty)return;
    final code=accessCode.text.trim();
    if(code.isEmpty){notice('Informe o código de acesso do piloto antes de gerar.');return;}
    final accepted=await showDialog<bool>(context:context,builder:(ctx)=>AlertDialog(
      title:const Text('Enviar ao Gemini?'),
      content:const Text('As referências e instruções serão enviadas ao Google. O plano gratuito pode usar dados para melhorar produtos. Use apenas desenhos fictícios ou autorizados. O servidor utiliza a chave centralizada, sem expô-la ao aplicativo.'),
      actions:[TextButton(onPressed:()=>Navigator.pop(ctx,false),child:const Text('Cancelar')),FilledButton(onPressed:()=>Navigator.pop(ctx,true),child:const Text('Enviar e gerar'))]));
    if(accepted!=true||!mounted)return;
    setState((){busy=true;questions=[];warnings=[];status='Gemini: interpretando desenhos e cotas...';});
    try{
      final result=await analyzeReferences(List<File>.of(references),code,instructions.text);
      if(!mounted)return;
      if(result.questions.isNotEmpty){
        setState((){questions=result.questions;warnings=result.warnings;status='Há medidas ou detalhes a esclarecer. Responda nas instruções e gere novamente.';});
        return;
      }
      final model=result.model!;
      final confirmation=await showDialog<bool>(context:context,builder:(ctx)=>AlertDialog(
        title:const Text('Revisar interpretação'),
        content:SingleChildScrollView(child:Text('Peças: ${model.pieces.length}\\nDimensões (mm): ${model.bounds.map((v)=>v.toStringAsFixed(1)).join(" × ")}\\nPossíveis interferências: ${model.overlaps().length}\\n\\n${result.warnings.join("\\n")}\\nConfira o modelo com o desenho antes de exportar.')),
        actions:[TextButton(onPressed:()=>Navigator.pop(ctx,false),child:const Text('Cancelar')),FilledButton(onPressed:()=>Navigator.pop(ctx,true),child:const Text('Usar modelo'))]));
      if(!mounted)return;
      if(confirmation==true){
        setState((){pieces=model.pieces;warnings=result.warnings;status='Modelo gerado pelo Gemini. Revise a geometria antes de exportar.';});
      }else{notice('Modelo anterior preservado.');}
    }catch(e){notice('Não foi possível gerar: $e');}
    finally{if(mounted)setState(()=>busy=false);}
  }
  Future<void> openProject() async{
    try{
      final result=await FilePicker.platform.pickFiles(type:FileType.custom,allowedExtensions:['json']);
      if(result==null)return;
      final file=result.files.single.path;
      if(file==null)throw const FormatException('Arquivo inacessível.');
      final model=Model.parse(await File(file).readAsString());
      if(mounted)setState((){pieces=model.pieces;photo=null;references.clear();questions=[];warnings=[];status='Projeto aberto.';});
    }catch(e){notice('Projeto inválido: $e');}
  }
  Future<void> edit([int? index])async{
    final old=index==null?null:pieces[index];
    final name=TextEditingController(text:old?.name??'Peça ${pieces.length+1}');
    final values=[...(old?.origin??[0.0,0.0,0.0]),...(old?.size??[100.0,100.0,18.0])];
    final fields=values.map((v)=>TextEditingController(text:v.toString())).toList();
    var shape=old?.shape??'box';String? error;
    final result=await showDialog<Piece>(context:context,builder:(ctx)=>StatefulBuilder(builder:(ctx,update)=>AlertDialog(
      title:Text(old==null?'Nova peça':'Editar peça'),
      content:SingleChildScrollView(child:Column(mainAxisSize:MainAxisSize.min,children:[
        TextField(controller:name,decoration:const InputDecoration(labelText:'Nome')),
        DropdownButton<String>(value:shape,isExpanded:true,items:const [DropdownMenuItem(value:'box',child:Text('Chapa / bloco')),DropdownMenuItem(value:'cylinder',child:Text('Cilindro vertical'))],onChanged:(s)=>update(()=>shape=s!)),
        const Text('Todas as medidas em milímetros. X = largura, Y = profundidade, Z = altura.'),
        for(var i=0;i<6;i++)TextField(controller:fields[i],keyboardType:const TextInputType.numberWithOptions(decimal:true,signed:true),decoration:InputDecoration(labelText:['Posição X','Posição Y','Posição Z','Largura / diâmetro','Profundidade / diâmetro','Altura'][i])),
        if(error!=null)Text(error!,style:const TextStyle(color:Colors.red))
      ])),actions:[TextButton(onPressed:()=>Navigator.pop(ctx),child:const Text('Cancelar')),FilledButton(onPressed:(){
        try{
          final v=fields.map((c)=>double.parse(c.text.replaceAll(',','.'))).toList();
          final p=Piece(name.text.trim(),shape,v.sublist(0,3),v.sublist(3),color:old?.color??0xffe5e1d9);
          final next=[...pieces];if(index==null){next.add(p);}else{next[index]=p;}Model(next);
          Navigator.pop(ctx,p);
        }catch(e){update(()=>error=e.toString());}
      },child:const Text('Salvar'))])));
    name.dispose();for(final c in fields){c.dispose();}
    if(result!=null&&mounted)setState((){if(index==null){pieces.add(result);}else{pieces[index]=result;}status='Peças atualizadas. Confira todas as medidas antes de exportar.';});
  }
  Future<void> export(String format)async{
    final loose=format=='dxf_faces';
    final ext=loose?'dxf':format;
    try{
      final model=Model(pieces);
      final accepted=await showDialog<bool>(context:context,builder:(ctx)=>AlertDialog(title:const Text('Conferir exportação'),content:Text('Dimensões gerais (mm): ${model.bounds.map((n)=>n.toStringAsFixed(1)).join(" × ")}. Possíveis interferências: ${model.overlaps().length}. Confirme as medidas. Não é um projeto executivo validado.'),actions:[TextButton(onPressed:()=>Navigator.pop(ctx,false),child:const Text('Voltar')),FilledButton(onPressed:()=>Navigator.pop(ctx,true),child:const Text('Exportar'))]));
      if(accepted!=true)return;
      final dir=await getTemporaryDirectory();final suffix=ext=='dxf'?(loose?'_faces':'_pecas'):'';
      final file=File('${dir.path}/Forma3D_${DateTime.now().millisecondsSinceEpoch}$suffix.$ext');
      if(ext=='skp'){exportSkp(model,file.path);}else{await file.writeAsString(switch(ext){'dxf'=>model.dxf(grouped:!loose),'obj'=>model.obj(),'stl'=>model.stl(),_=>model.json()});}
      await Share.shareXFiles([XFile(file.path)],text:'Projeto Forma3D');
      notice('Arquivo $ext gerado.');
    }catch(e){notice('Falha na exportação: $e');}
  }
  @override Widget build(BuildContext context){
    final model=pieces.isEmpty?null:Model(pieces);
    return Scaffold(appBar:AppBar(title:const Text('Forma3D • Preview'),actions:[IconButton(tooltip:'Abrir projeto',onPressed:busy?null:openProject,icon:const Icon(Icons.folder_open))]),body:SafeArea(child:ListView(padding:const EdgeInsets.all(16),children:[
      Text('01  Referência',style:Theme.of(context).textTheme.titleLarge),
      const SizedBox(height:8),
      Wrap(spacing:8,runSpacing:8,children:[FilledButton.icon(onPressed:busy?null:()=>capture(ImageSource.camera),icon:const Icon(Icons.camera_alt),label:const Text('Fotografar')),OutlinedButton.icon(onPressed:busy?null:()=>capture(ImageSource.gallery),icon:const Icon(Icons.photo_library),label:const Text('Galeria'))]),
      OutlinedButton.icon(onPressed:busy?null:importReferences,icon:const Icon(Icons.attach_file),label:const Text('Adicionar imagens / PDF')),
      if(photo!=null)Padding(padding:const EdgeInsets.symmetric(vertical:12),child:Image.file(photo!,height:180,fit:BoxFit.contain)),
      for(final file in references) ListTile(dense:true,title:Text(file.uri.pathSegments.last),trailing:IconButton(onPressed:busy?null:()=>setState((){references.remove(file);if(photo==file)photo=null;questions=[];warnings=[];}),icon:const Icon(Icons.close))),
      Text('IA online (Gemini)',style:Theme.of(context).textTheme.titleMedium),
      TextField(controller:accessCode,enabled:!busy,obscureText:true,autocorrect:false,enableSuggestions:false,decoration:const InputDecoration(labelText:'Código de acesso Forma3D (piloto)',helperText:'Fornecido pelo administrador. Não é uma chave Gemini.')),
      TextField(controller:instructions,enabled:!busy,maxLines:4,decoration:const InputDecoration(labelText:'Instruções / medidas complementares (opcional)',hintText:'Deixe vazio se o desenho estiver completo.')),
      if(questions.isNotEmpty) ...[const Text('Informações necessárias:',style:TextStyle(fontWeight:FontWeight.bold)),for(final q in questions) Text('• $q')],
      if(warnings.isNotEmpty) ...[const Text('Observações da IA:'),for(final w in warnings) Text('• $w')],
      const SizedBox(height:12),
      FilledButton.icon(onPressed:busy||references.isEmpty?null:generate,icon:const Icon(Icons.auto_awesome),label:const Text('Gerar modelo 3D automaticamente')),
      if(busy)const LinearProgressIndicator(),
      const Divider(height:32),
      Text('02  Componentes (mm)',style:Theme.of(context).textTheme.titleLarge),
      const Text('Revise as peças geradas. Edição manual opcional.'),
      for(var i=0;i<pieces.length;i++)ListTile(contentPadding:EdgeInsets.zero,title:Text(pieces[i].name),subtitle:Text('${pieces[i].shape} • ${pieces[i].size.join(" × ")}'),onTap:busy?null:()=>edit(i),trailing:IconButton(icon:const Icon(Icons.delete_outline),onPressed:busy?null:()=>setState(()=>pieces.removeAt(i)))),
      OutlinedButton.icon(onPressed:busy?null:()=>edit(),icon:const Icon(Icons.add),label:const Text('Adicionar peça')),
      const Divider(height:32),
      Text('03  Prévia 3D',style:Theme.of(context).textTheme.titleLarge),
      Container(height:300,decoration:BoxDecoration(color:const Color(0xffedf1f5),borderRadius:BorderRadius.circular(16)),child:GestureDetector(onPanUpdate:(d)=>setState((){yaw+=d.delta.dx*.012;pitch=(pitch+d.delta.dy*.012).clamp(-1.5,1.5).toDouble();}),child:CustomPaint(painter:Preview(model,yaw,pitch),child:const SizedBox.expand()))),
      if(model!=null)Text('Dimensões gerais: ${model.bounds.map((v)=>v.toStringAsFixed(1)).join(" × ")} mm • ${model.overlaps().length} possíveis interferências'),
      const SizedBox(height:12),
      Wrap(spacing:8,children:[for(final ext in ['skp','dxf_faces','dxf','obj','stl','json'])OutlinedButton(onPressed:model==null||busy?null:()=>export(ext),child:Text(ext=='dxf_faces'?'DXF • faces soltas':ext=='dxf'?'DXF • por peças':ext.toUpperCase()))]),
      const Padding(padding:EdgeInsets.only(top:8),child:Text('DXF faces soltas: cada superfície é selecionável no AutoCAD. DXF por peças: blocos independentes. Coordenadas em mm; configure a unidade no CAD.')),
      const SizedBox(height:12),Text(status),
    ])));
  }
}
class Preview extends CustomPainter{
  final Model? model;final double yaw,pitch;
  Preview(this.model,this.yaw,this.pitch);
  @override void paint(Canvas canvas,Size size){
    if(model==null)return;
    final faces=<({List<Offset> pts,double depth,Color color})>[];
    final all=<Offset>[];
    for(final p in model!.pieces){
      final projected=p.vertices.map((v){
        final x=v[0]*math.cos(yaw)-v[1]*math.sin(yaw);
        final y=v[0]*math.sin(yaw)+v[1]*math.cos(yaw);
        return (pt:Offset(x,-v[2]*math.cos(pitch)+y*math.sin(pitch)),depth:y*math.cos(pitch)+v[2]*math.sin(pitch));
      }).toList();
      all.addAll(projected.map((v)=>v.pt));
      for(final f in p.faces){
        faces.add((pts:f.map((i)=>projected[i].pt).toList(),depth:f.map((i)=>projected[i].depth).reduce((a,b)=>a+b)/f.length,color:Color(p.color)));
      }
    }
    final minX=all.map((p)=>p.dx).reduce(math.min),maxX=all.map((p)=>p.dx).reduce(math.max),minY=all.map((p)=>p.dy).reduce(math.min),maxY=all.map((p)=>p.dy).reduce(math.max);
    final scale=math.min((size.width-36)/math.max(1,maxX-minX),(size.height-36)/math.max(1,maxY-minY));
    Offset transform(Offset p)=>Offset(size.width/2+(p.dx-(minX+maxX)/2)*scale,size.height/2+(p.dy-(minY+maxY)/2)*scale);
    faces.sort((a,b)=>b.depth.compareTo(a.depth));
    for(final f in faces){
      final path=Path()..addPolygon(f.pts.map(transform).toList(),true);
      canvas.drawPath(path,Paint()..color=f.color);
      canvas.drawPath(path,Paint()..color=const Color(0xff687581)..style=PaintingStyle.stroke..strokeWidth=.7);
    }
  }
  @override bool shouldRepaint(covariant Preview oldDelegate)=>true;
}

class GeminiResult {
  final Model? model;
  final List<String> questions,warnings;
  GeminiResult(this.model,this.questions,this.warnings);
  factory GeminiResult.parse(String text){
    final data=jsonDecode(text) as Map<String,dynamic>;
    final questions=(data['questions'] as List).map((v)=>v as String).where((v)=>v.trim().isNotEmpty).toList();
    final warnings=(data['warnings'] as List).map((v)=>v as String).toList();
    if(questions.isNotEmpty)return GeminiResult(null,questions,warnings);
    final model=Model.parse(text);
    final bounds=(data['overall_mm'] as List).map((v)=>(v as num).toDouble()).toList();
    if(bounds.length!=3||bounds.any((v)=>!v.isFinite||v<=0))throw const FormatException('Dimensões gerais ausentes ou inválidas.');
    for(var i=0;i<3;i++){
      if((bounds[i]-model.bounds[i]).abs()>0.5)throw const FormatException('A geometria não corresponde às dimensões gerais informadas pela IA. Revise o desenho.');
    }
    return GeminiResult(model,questions,warnings);
  }
}

Future<GeminiResult> analyzeReferences(List<File> refs,String code,String instructions) async {
  if(refs.isEmpty||refs.length>8)throw const FormatException('Selecione de 1 a 8 referências.');
  if(instructions.length>6000)throw const FormatException('Instruções muito longas.');
  final parts=<Map<String,String>>[];
  var total=0;
  for(final f in refs){
    final ext=f.path.split('.').last.toLowerCase();
    final mime=const {'jpg':'image/jpeg','jpeg':'image/jpeg','png':'image/png','webp':'image/webp','pdf':'application/pdf'}[ext];
    if(mime==null)throw const FormatException('Formato de referência não suportado.');
    total+=await f.length();
    if(total>12*1024*1024)throw const FormatException('Referências excedem 12 MB no total.');
    parts.add({'mimeType':mime,'data':base64Encode(await f.readAsBytes())});
  }
  final client=HttpClient()..connectionTimeout=const Duration(seconds:90);
  try{
    final uri=Uri.https('forma3d-api-pecl.onrender.com','/v1/generate');
    final request=await client.postUrl(uri);
    request.followRedirects=false;
    request.headers.set('Authorization','Bearer $code');
    request.headers.contentType=ContentType.json;
    request.write(jsonEncode({'references':parts,'instructions':instructions}));
    final response=await request.close().timeout(const Duration(minutes:5));
    final body=await utf8.decoder.bind(response).join().timeout(const Duration(minutes:1));
    if(response.statusCode!=200){
      final status=response.statusCode;
      if(status==429)throw const FormatException('Limite temporário de gerações atingido. Tente novamente mais tarde.');
      if(status==401)throw const FormatException('Código de acesso inválido.');
      if(status==503)throw const FormatException('Servidor ainda não configurado.');
      if(status==502)throw const FormatException('Gemini indisponível. Contate o administrador.');
      throw FormatException('Servidor retornou HTTP $status.');
    }
    final payload=jsonDecode(body) as Map<String,dynamic>;
    final candidates=payload['candidates'] as List?;
    if(candidates==null||candidates.isEmpty)throw const FormatException('Gemini não retornou um resultado.');
    final candidate=candidates.first as Map;
    if(candidate['finishReason']!='STOP')throw const FormatException('Resposta incompleta ou bloqueada pelo Gemini.');
    final output=(candidate['content']['parts'] as List).where((p)=>p['thought']!=true&&p['text'] is String).map((p)=>p['text'] as String).join();
    return GeminiResult.parse(output);
  } on TimeoutException {
    throw const FormatException('Tempo limite excedido. Tente novamente quando a conexão estiver estável.');
  } on SocketException {
    throw const FormatException('Sem conexão com o servidor Forma3D. Verifique a internet.');
  } finally {client.close(force:true);}
}
