"""Validate package references, source identifiers, textures and Lua 5.2 syntax."""
import argparse
import sys
import xml.etree.ElementTree as ET
from pathlib import Path

ROOT=Path(__file__).resolve().parents[1]
sys.path.insert(0,str(ROOT/'.local-tools/python'))
from PIL import Image
from lupa.lua52 import LuaRuntime

def validate(game, mod=None):
    mod=Path(mod).resolve() if mod is not None else ROOT/'System-Aegis'
    files=list(mod.glob('*.xml'))
    for path in files: ET.parse(path)
    manifest=ET.parse(mod/'filelist.xml').getroot()
    for entry in manifest:
        assert (mod/entry.attrib['file'].replace('%ModDir%/','')).is_file(),entry.attrib
    # Validate every packaged XML asset, not just the original combat tool.
    for file in files:
        for node in ET.parse(file).getroot().iter():
            for attribute in ('file','texture'):
                ref=node.get(attribute,'')
                if not ref.startswith('%ModDir%/'):continue
                asset=mod/ref.removeprefix('%ModDir%/')
                assert asset.is_file(),(file,ref)
                if attribute=='texture':
                    with Image.open(asset) as image:
                        if node.get('compress','true').lower()=='true':
                            assert image.width%4==0 and image.height%4==0,(file,ref,image.size)
                        if node.get('sourcerect'):
                            x,y,w,h=map(int,node.get('sourcerect').split(','))
                            assert x>=0 and y>=0 and x+w<=image.width and y+h<=image.height,(file,ref)
                elif asset.suffix.lower()=='.ogg':
                    assert asset.read_bytes().startswith(b'OggS'),asset
    for file in list((mod/'Assets/AegisHeadsets').glob('*.png'))+list((mod/'Assets/AegisModules').glob('*.png')):
        with Image.open(file) as image:
            assert image.mode=='RGBA' and image.getchannel('A').getextrema()[0]==0,file
    combat=ET.parse(mod/'aegis_combat.xml').getroot().find('Item')
    assert combat.attrib['identifier']=='aegiscombattool'
    assert combat.find('Holdable').attrib['slots']=='Any,RightHand+LeftHand'
    assert combat.find('ItemContainer').attrib['capacity']=='1'
    assert len(combat.find('CustomInterface').findall('TickBox'))==3
    sounds=ET.parse(mod/'aegis_combat_sounds.xml').getroot()
    for entry in sounds:
        ref=entry.attrib['file']
        if ref.startswith('%ModDir%/'):
            path=mod/ref.replace('%ModDir%/','')
            assert path.is_file() and path.read_bytes().startswith(b'OggS'),path
        elif game:
            assert (game/ref).is_file(),ref
    for texture in combat.iter():
        if 'texture' in texture.attrib and texture.attrib['texture'].startswith('%ModDir%/'):
            path=mod/texture.attrib['texture'].replace('%ModDir%/','')
            with Image.open(path) as image:
                x,y,w,h=map(int,texture.attrib['sourcerect'].split(','))
                assert x>=0 and y>=0 and x+w<=image.width and y+h<=image.height,path
    for path in (mod/'Assets/AegisCombat').glob('*.png'):
        with Image.open(path) as image:
            assert image.mode=='RGBA' and image.getchannel('A').getextrema()[0]==0,path
            if path.stem.startswith('shield-'):
                assert image.size in {(624,624),(1254,1254)}, (path, image.size)
    lua=LuaRuntime()
    scripts=list((mod/'Lua').rglob('*.lua'))
    for path in scripts:lua.execute('assert(load(...))',path.read_text(encoding='utf-8'))
    if game:
        known=set()
        for path in (game/'Content/Items').rglob('*.xml'):
            try: root=ET.parse(path).getroot()
            except ET.ParseError:continue
            known.update(i.get('identifier','').lower() for i in root.iter('Item'))
        for path in files:
            known.update(i.get('identifier','').lower() for i in ET.parse(path).getroot().iter('Item'))
        for path in files:
            for recipe in ET.parse(path).getroot().iter('Fabricate'):
                for entry in recipe.findall('RequiredItem'):
                    assert entry.attrib['identifier'].lower() in known,(path,entry.attrib)
    print(f'Content valid [{mod.name}]: {len(files)} XML, {len(scripts)} Lua 5.2 modules, alpha PNGs and frame rectangles; recipe identifiers checked={bool(game)}')

if __name__=='__main__':
    parser=argparse.ArgumentParser()
    parser.add_argument('--game',type=Path)
    parser.add_argument('--mod',type=Path,default=ROOT/'System-Aegis')
    args=parser.parse_args()
    validate(args.game,args.mod)
