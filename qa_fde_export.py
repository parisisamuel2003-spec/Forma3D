"""QA only: export three reviewed FDE board blanks; not product recognition."""
import argparse
import json
from pathlib import Path

from engine import parse_geometry, skp
from export_files import free_stem, write_new_file
from qa_fde_gv02 import read_key


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('rev4')
    parser.add_argument('rev2')
    parser.add_argument('out', type=Path)
    args = parser.parse_args()
    pieces = read_key(args.rev4, 4)
    control = read_key(args.rev2, 2)
    if pieces['conjunto'][2] == control['conjunto'][2]:
        raise ValueError('A diferença de revisão precisa estar presente no controle.')
    args.out.mkdir(parents=True, exist_ok=True)
    reports = []
    for label, bounds in pieces.items():
        if label == 'conjunto':
            continue
        name = 'REVISAO_NAO_FABRICAR_GV02_R4_' + label.replace(' ', '_')
        model = {'unit':'mm','overall_mm':list(bounds),'questions':[],'warnings':[],
                 'pieces':[{'name':name,'shape':'box','size_mm':list(bounds),'origin_mm':[0,0,0]}]}
        spec, parts, questions, _ = parse_geometry(model)
        if questions or len(parts) != 1 or tuple(parts[0].size) != bounds:
            raise ValueError(label)
        target = args.out / (free_stem(args.out, name, ['.skp']) + '.skp')
        write_new_file(target, lambda path: skp(spec, parts, path))
        reports.append({'file':target.name,'xyz_mm':bounds})
    print(json.dumps(reports))


if __name__ == '__main__':
    main()
