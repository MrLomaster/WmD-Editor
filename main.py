import re
from pathlib import Path
import shutil as sh
import struct
import subprocess
from itertools import chain
    
# --------------------------------------------- Пути к файлам ------------------------------------
MAIN_PATH_TO = Path(r'') # Куда переносим юнитов (путь до INI)
MAIN_PATH_FROM = Path(r'') # Откуда берём юнитов для переноса (путь до INI)

# Пример как это должно выглядеть:
# MAIN_PATH_TO = Path(r'F:\Games\Command Conquer Generals - Zero Hour\Command & Conquer(tm) Generals Zero Hour\GLM\THE END OF DAYS\Addons\Where my Doshik\1.48\Data\INI')
# MAIN_PATH_FROM = Path(r'F:\Games\Command Conquer Generals - Zero Hour\Command & Conquer(tm) Generals Zero Hour\GLM\SD\v25\Data\INI')
# ------------------------------------------------------------------------------------------------
    
# --------------------------------------------- Словари ------------------------------------------
# Ключевые слова, где нету знака "равно" (=)
WORDS_OBJECT1 = ["DefaultConditionState", "Object",
        "ArmorSet", "WeaponSet", "ConditionState",
        "Prerequisites", "UnitSpecificSounds",
        "Turret", "UnitSpecificFX", "ObjectReskin",
        "GridDecalTemplate", "DeliveryDecal",
        "AttackAreaDecal", "AltTurret", "TargetingReticleDecal", 'TransitionState']
    
# Ключевые слова, где есть знак "равно" (=)
WORDS_OBJECT2 = ["Draw", "ConditionState", "Behavior",
        "TransitionState",  "Body", "ClientUpdate"]
    
WORDS_FX        = ["FXList", "Tracer", "FXListAtBonePos", "Sound", "ParticleSystem", "ViewShake", "TerrainScorch", "LightPulse"]
WORDS_OCL       = ["ObjectCreationList", "CreateObject", "Attack", "CreateDebris", "DeliverPayload", "DeliveryDecal", "ApplyRandomForce", "FireWeapon"]
WORDS_AUDIO     = ["AudioEvent", "DialogEvent"]
    
WORD_ARMOR      = "Armor"
WORD_CBTN       = "CommandButton"
WORD_CSET       = "CommandSet"
WORD_LOCOMOTOR  = "Locomotor"
WORD_PARTICLE   = "ParticleSystem"
WORD_SCIENCE    = "Science"
WORD_SPECIAL    = "SpecialPower"
WORD_UPGRADE    = "Upgrade"
WORD_WEAPON     = "Weapon"
WORD_IMAGE      = 'MappedImage'
    
REDUCT_TO_FULL = {
    'Object':       'Object',
    'FX':           'FXList',
    'OCL':          'ObjectCreationList',
    'Armor':        'Armor',
    'CBTN':         'CommandButton',
    'CSET':         'CommandSet',
    'Locomotor':    'Locomotor',
    'Particle':     'ParticleSystem',
    'Science':      'Science',
    'Audio':        'AudioEvent',
    'Special':      'SpecialPower',
    'Upgrade':      'Upgrade',
    'Weapon':       'Weapon',
    'Image' :       'MappedImage',
    'Model' :       '',
    'Sound':        '',
    'Mapped':       ''
}
    
DEPS_FOR_OBJECT = {
    'Object':       ['FinalRubbleObject', 'FlareTemplateName', 'PayloadTemplateName', 'SpecialObject', 'Rider1', 'Rider2', 'Rider3',
                    'Rider4', 'Rider5', 'Rider6', 'Rider7', 'Rider8', 'BuildVariations', 'SpawnTemplateName', 'Object'],
    'FX':           ['DamageFX', 'FX', 'FXOnGroundDeath', 'FXInitialDeath', 'DeathFX', 'ReallyDamagedFXList1', 'DamagedFXList1',
                    'RubbleFXList1', 'RubbleFXList2', 'BoostFX', 'IgnitionFX', 'BallisticDiveFX'],
    'OCL':          ['CreationList', 'OCL', 'UpgradeObject', 'OCLEjectPilot', 'OCLHitGround', 'OCLFinalBlowUp', 'OCLInitialDeath',
                    'OCLSecondary', 'InitialPayload', 'UpgradeOCL', 'RevealLevel', 'GroundCreationList', 'BoosterOCL', 'BallisticDiveOCL'],
    'Armor':        ['Armor'],
    'CBTN':         [],
    'CSET':         ['CommandSet', 'Rider1', 'Rider2', 'Rider3', 'Rider4', 'Rider5', 'Rider6', 'Rider7', 'Rider8'],
    'Locomotor':    ['Locomotor'],
    'Particle':     ['Dust', 'DirtSpray', 'PowerslideSpray', 'ReallyDamagedParticleSystem1', 'DamagedParticleSystem1',
                    'RubbleParticleSystem1', 'ParticleSysBone'],
    'Science':      ['Science', 'UpgradeOCL', 'ScienceRequired'],
    'Audio':        ['VoiceSelect', 'VoiceMove', 'VoiceAttackAir', 'VoiceGuard', 'SoundAmbient', 'VoiceCreate', 'VoiceGarrison',
                    'VoiceLowFuel', 'VoiceEject', 'Afterburner', 'TurretMoveStart', 'TurretMoveLoop', 'TruckLandingSound', 'VoiceNoBuild',
                    'TruckPowerslideSound', 'VoiceEnter', 'UnpackSound', 'EnterSound', 'ExitSound', 'VoiceBuildResponse', 'VoiceDisarm',
                    'VoiceRepair', 'VoiceMelee', 'BallisticDiveSound'],
    'Special':      ['SpecialPowerTemplate'],
    'Upgrade':      ['UpgradeCameo', 'TriggeredBy'],
    'Weapon':       ['Weapon', 'CollideWeapon', 'ReactionWeaponPristine', 'ReactionWeaponDamaged', 'ReactionWeaponReallyDamaged',
                    'ReactionWeaponRubble', 'DeathWeapon', 'WeaponTemplate', 'Warhead', 'ClusterWeapon'],
    'Image':        ['SelectPortrait', 'ButtonImage'],
    'Model':        ['Model'],
    'Sound':        []
}
    
    
DEPS_FOR_FX = {
    'Object':       [],
    'FX':           [],
    'OCL':          [],
    'Armor':        [],
    'CBTN':         [],
    'CSET':         [],
    'Locomotor':    [],
    'Particle':     ['ParticleSystem'],
    'Science':      [],
    'Audio':        ['Sound'],
    'Special':      [],
    'Upgrade':      [],
    'Weapon':       [],
    'Image':        [],
    'Model':        [],
    'Sound':        [],
    'Mapped':       []
}
    
    
DEPS_FOR_OCL = {
    'Object':       ['ObjectNames', 'Transport', 'VisiblePayloadTemplateName'],
    'FX':           [],
    'OCL':          [],
    'Armor':        [],
    'CBTN':         [],
    'CSET':         [],
    'Locomotor':    [],
    'Particle':     ['ParticleSystem'],
    'Science':      [],
    'Audio':        ['Sound'],
    'Special':      [],
    'Upgrade':      ['Upgrade'],
    'Weapon':       ['Weapon', 'VisiblePayloadWeaponTemplate'],
    'Image' :       [],
    'Model' :       ['ModelNames'],
    'Sound':        [],
    'Mapped':       []
}
    
    
DEPS_FOR_CBTN = {
    'Object':       ['Object'],
    'FX':           [],
    'OCL':          [],
    'Armor':        [],
    'CBTN':         [],
    'CSET':         [],
    'Locomotor':    [],
    'Particle':     ['ParticleSystem'],
    'Science':      ['Science'],
    'Audio':        ['Sound'],
    'Special':      ['SpecialPower'],
    'Upgrade':      ['Upgrade'],
    'Weapon':       [],
    'Image' :       ['ButtonImage'],
    'Model' :       [],
    'Sound':        [],
    'Mapped':       []
}
    
    
DEPS_FOR_CSET = {
    'Object':       [],
    'FX':           [],
    'OCL':          [],
    'Armor':        [],
    'CBTN':         ['1', '2', '3', '4', '5', '6', '7', '8', '9', '10', '11', '12', '13', '14', '15', '16', '17', '18'],
    'CSET':         [],
    'Locomotor':    [],
    'Particle':     [],
    'Science':      [],
    'Audio':        [],
    'Special':      [],
    'Upgrade':      [],
    'Weapon':       [],
    'Image' :       [],
    'Model' :       [],
    'Sound':        [],
    'Mapped':       []
}
    
    
DEPS_FOR_PARTICLE = {
    'Object':       [],
    'FX':           [],
    'OCL':          [],
    'Armor':        [],
    'CBTN':         [],
    'CSET':         [],
    'Locomotor':    [],
    'Particle':     ['PerParticleAttachedSystem'],
    'Science':      [],
    'Audio':        [],
    'Special':      [],
    'Upgrade':      [],
    'Weapon':       [],
    'Image' :       [],
    'Model' :       [],
    'Sound':        [],
    'Mapped':       ['ParticleName']
}
    
    
DEPS_FOR_SPECIAL = {
    'Object':       [],
    'FX':           [],
    'OCL':          [],
    'Armor':        [],
    'CBTN':         [],
    'CSET':         [],
    'Locomotor':    [],
    'Particle':     [],
    'Science':      ['RequiredScience'],
    'Audio':        ['InitiateSound', 'InitiateAtLocationSound'],
    'Special':      [],
    'Upgrade':      [],
    'Weapon':       [],
    'Image' :       [],
    'Model' :       [],
    'Sound':        [],
    'Mapped':       []
}
    
    
DEPS_FOR_UPGRADE = {
    'Object':       [],
    'FX':           [],
    'OCL':          [],
    'Armor':        [],
    'CBTN':         [],
    'CSET':         [],
    'Locomotor':    [],
    'Particle':     [],
    'Science':      [],
    'Audio':        ['ResearchSound', 'UnitSpecificSound'],
    'Special':      [],
    'Upgrade':      [],
    'Weapon':       [],
    'Image' :       [],
    'Model' :       [],
    'Sound':        [],
    'Mapped':       []
}
    
    
DEPS_FOR_WEAPON = {
    'Object':       ['ProjectileObject', 'ZeroScatterMarker'],
    'FX':           ['ProjectileDetonationFX', 'FireFX'],
    'OCL':          ['ProjectileDetonationOCL', 'FireOCL'],
    'Armor':        [],
    'CBTN':         [],
    'CSET':         [],
    'Locomotor':    [],
    'Particle':     ['ProjectileExhaust'],
    'Science':      [],
    'Audio':        ['FireSound'],
    'Special':      [],
    'Upgrade':      ['ScatterRadiusUpgrade'],
    'Weapon':       [],
    'Image' :       [],
    'Model' :       [],
    'Sound':        [],
    'Mapped':       []
}
    
DEPS_FOR_AUDIO = {
    'Object':       [],
    'FX':           [],
    'OCL':          [],
    'Armor':        [],
    'CBTN':         [],
    'CSET':         [],
    'Locomotor':    [],
    'Particle':     [],
    'Science':      [],
    'Audio':        [],
    'Special':      [],
    'Upgrade':      [],
    'Weapon':       [],
    'Image' :       [],
    'Model' :       [],
    'Sound':        ['Sounds'],
    'Mapped':       []
}
    
DEPS_FOR_IMAGE = {
    'Object':       [],
    'FX':           [],
    'OCL':          [],
    'Armor':        [],
    'CBTN':         [],
    'CSET':         [],
    'Locomotor':    [],
    'Particle':     [],
    'Science':      [],
    'Audio':        [],
    'Special':      [],
    'Upgrade':      [],
    'Weapon':       [],
    'Image' :       [],
    'Model' :       [],
    'Sound':        [],
    'Mapped':       ['Texture']
}
    
    
DEPS_FOR = {
    'Object':       DEPS_FOR_OBJECT,
    'FX':           DEPS_FOR_FX,
    'OCL':          DEPS_FOR_OCL,
    'Armor':        {},
    'CBTN':         DEPS_FOR_CBTN,
    'CSET':         DEPS_FOR_CSET,
    'Locomotor':    {},
    'Particle':     DEPS_FOR_PARTICLE,
    'Science':      {},
    'Audio':        DEPS_FOR_AUDIO,
    'Special':      DEPS_FOR_SPECIAL,
    'Upgrade':      DEPS_FOR_UPGRADE,
    'Weapon':       DEPS_FOR_WEAPON,
    'Image' :       DEPS_FOR_IMAGE,
    'Model':        {},
    'Sound':        {},
    'Mapped':       {}
}
# ------------------------------------------------------------------------------------------------
    
# Массивы массивов, где хранятся такие данные как начало блока, конец блока и заглавная строчка начала блока
indexs = {
    'Object':       [],
    'FX':           [],
    'OCL':          [],
    'Armor':        [],
    'CBTN':         [],
    'CSET':         [],
    'Locomotor':    [],
    'Particle':     [],
    'Science':      [],
    'Audio':        [],
    'Special':      [],
    'Upgrade':      [],
    'Weapon':       [],
    'Image' :       [],
    'Model':        [],
    'Sound':        [],
    'Mapped':       []
}
    
All_Deps = {
    'Object':       [],
    'FX':           [],
    'OCL':          [],
    'Armor':        [],
    'CBTN':         [],
    'CSET':         [],
    'Locomotor':    [],
    'Particle':     [],
    'Science':      [],
    'Audio':        [],
    'Special':      [],
    'Upgrade':      [],
    'Weapon':       [],
    'Image':        [],
    'Model':        [],
    'Sound':        [],
    'Mapped':       []
}
    
All_Texts = {
    'Object':       [],
    'FX':           [],
    'OCL':          [],
    'Armor':        [],
    'CBTN':         [],
    'CSET':         [],
    'Locomotor':    [],
    'Particle':     [],
    'Science':      [],
    'Audio':        [],
    'Special':      [],
    'Upgrade':      [],
    'Weapon':       [],
    'Image':        [],
    'Model':        [],
    'Sound':        [],
    'Mapped':       []
}
    
All_Texts_WmD = {
    'Object':       [],
    'FX':           [],
    'OCL':          [],
    'Armor':        [],
    'CBTN':         [],
    'CSET':         [],
    'Locomotor':    [],
    'Particle':     [],
    'Science':      [],
    'Audio':        [],
    'Special':      [],
    'Upgrade':      [],
    'Weapon':       [],
    'Image':        [],
    'Model':        [],
    'Sound':        [],
    'Mapped':       []
}
    
def create_big_file(path):
    PATH_IMAGE  = path / '.Editor/this_Image.ini'
    PATH_OBJECT = path / '.Editor/this_Object.ini'
    
    root_to_object = path / "Object"
    root_to_image = path / "MappedImages"
    
    buf = path / '.Editor'
    buf = buf.mkdir(parents=True, exist_ok=True)
    
    f2 = open(PATH_OBJECT, 'wb')
    
    for filepath in root_to_object.rglob('*.ini'):
        if filepath.is_file():
            with open(filepath, 'rb') as f:
                try:
                    for line in f.readlines():
                        f2.write(line)
                    f2.write(b'\n')
                except Exception as e:
                    print(f'''В файле "{filepath}" произошла ошибка {e}. Это значит, что есть большая вероятность ошибки внутри этого объекта(ов).
                        Пожалуйста, проверьте этот файл и исправьте его любым возможным способом, после чего проведите эту процедуру ещё раз\n''')
    
    f2.close()
    
    buf = Path(PATH_IMAGE)
    buf = buf.parent.mkdir(parents=True, exist_ok=True)
    
    f_image = open(PATH_IMAGE, 'wb')
    
    for filepath in root_to_image.rglob('*.ini'):
        if filepath.is_file():
            with open(filepath, 'rb') as f:
                try:
                    for line in f.readlines():
                        f_image.write(line)
                    f_image.write(b'\n')
                except Exception as e:
                    print(f'''В файле "{filepath}" произошла ошибка {e}. Это значит, что есть большая вероятность ошибки внутри этого объекта(ов).
                        Пожалуйста, проверьте этот файл и исправьте его любым возможным способом, после чего проведите эту процедуру ещё раз\n''')
    
def good_list_string(text):
    list = []
    for s in text:
        list.append(good_string(s))
    return list
    
def good_string(string):
    '''
    Приводит "хз" строку в один стандартный вид.
    
    string - любая строка файла.
    Выход - очищенная от мусора строка
    '''
    
    # Очистка строки от табуляций
    while '\t' in string:
        string = string.replace('\t', ' ')
    
    # Очистка строки от двойный пробелов (максимум остаётся один)
    while '  ' in string:
        string = string.replace('  ', ' ')
    
    # Если в строке есть комментарии (;), то убираем их. Если его нет, то пропускаем этот пункт
    b = string.find(';')
    if b != -1:
        string = string[0:b]
    
    # Убираем пробелы из начала и конца
    string = string.strip()
    
    return string
    
def clear_screen():
    '''Очищает консоль без внешних команд. (ВЫКЛЮЧЕНО)'''
    # print('\033[2J\033[H', end='', flush=True)
    print()
    
def parsing_single_layout(text, keyword, index, mode=0):
    '''
    Парсер для файлов, у которых точно не могут быть вложений (или если они не имеют важности).
    Функцию стоит использовать осторожно, т.к. файлов без вложений крайне мало.
    Возможно использование parsing_multi_layout() будет более оправдано.
    
    text - текст из файла.\n
    keyword - ключевое слово
    '''
    
    deep = 0 # Текущая глубина вложенности
    
    for j1, j2 in enumerate(text, 1): # Перебор строк. j1 - номер строки, j2 - сама строка
        fn1 = r'\b' + keyword + r'[\s*]' # Шаблон строки [КЛЮЧЕВОЕ СЛОВО][][ИНДЕФИКАТОР]
        fn2 = r'\b' + keyword + r'[ ]?=[ ]?' # Шаблон строки [КЛЮЧЕВОЕ СЛОВО][]=[][ИНДЕФИКАТОР]
        good_str = good_string(j2) # Подготавливаем строку
    
        if (mode != 2 and re.match(fn1, good_str) and "=" not in good_str) or (mode != 1 and re.match(fn2, good_str)): # Если строка подходит под один из шаблонов, то...
            try:
                layout[deep] = j1 # ...мы запоминаем где начинается эта строка...
                deep += 1 # ...и увеличиваем уровень глубины вложенности
            except:
                print(deep, j1, good_str)
                return 0
    
        if good_str.lower() == 'end': # Если строка является окончанием блока, то...
            try:
                string = good_string(text[layout[deep -  1] - 1]) # ...запоминаем в отдельную переменную с чего всё началось...
            except:
                print("ОШИБКА!!!!! " + text[layout[deep - 1] - 1] + str(layout[deep - 1] - 1))
            indexs[index].append([layout[deep -  1], j1, string]) # ...далее заносим индекс начала и конца блока, не забывая про его первую строку...
            layout[deep - 1] = 0 #  ...после очищаем ячейку вложенности...
            deep -= 1 # ...и уменьшаем глубину вложенности
            if deep == -1: # Если глубина ушла в минус (а она не должна уходить в минус), то говорим об ошибке и завершаем программу
                print('Глубина ушла в минус! Проверьте End на этой строке: ', j1)
                #print(indexs[index], j1)
                return 0
    
def parsing_multi_layout(text, keywords1, keywords2, index):
    '''
    Почти тоже самое, что и parsing_single_layout(), но работает при внутренних вложенностях\n
    text - текст из файла.\n
    keywords1 - первый список ключевых слов (без знака "равно").\n
    keywords2 - второй список ключевых слов (со знаком "равно").
    '''
    
    deep = 0 # Текущая глубина вложенности
    
    for j1, j2 in enumerate(text, 1): # Перебор строк. j1 - номер строки, j2 - сама строка
        good_str = good_string(j2) # Подготавливаем строку
        if '=' not in good_str:
            for keyword in keywords1: # Перебор первого списка ключевых слов (без знака "равно")
                if keyword not in good_str: continue
                fn1 = r'\b' + keyword + r'\b\s?' # Шаблон строки [КЛЮЧЕВОЕ СЛОВО][]
                if re.match(fn1, good_str) and '=' not in good_str: # Если строка подходит под шаблон и там нету знака "равно", то...
                    try:
                        layout[deep] = j1 # ...запоминаем начало вложения...
                    except:
                        print(layout)
                        return 0
                    deep += 1 # ...увеличиваем глубину вложенности...
                    break # ...и заканчиваем цикл досрочно, чтобы сэкономить ресурсы программы
        else:
            for keyword in keywords2: # Перебор второго списка ключевых слов (со знаком "равно")
                if keyword not in good_str: continue
                fn2 = r'\b' + keyword + r'[ ]?=[ ]?' # Шаблон строки [КЛЮЧЕВОЕ СЛОВО][]=[]
                if re.match(fn2, good_str): # Если строка подходит под шаблон, то...
                    layout[deep] = j1 # ...запоминаем начало вложения...
                    deep += 1 # ...увеличиваем глубину вложенности...
                    break # ...и заканчиваем цикл досрочно, чтобы сэкономить ресурсы программы
        
        if good_str.lower() == 'end': # Если строка является окончанием блока, то...
            try:
                string = good_string(text[layout[deep -  1] - 1]) # ...запоминаем в отдельную переменную с чего всё началось...
            except:
                print("ОШИБКА!!!!! " + text[layout[deep - 1] - 1] + str(layout[deep - 1] - 1))
            indexs[index].append([layout[deep -  1], j1, string]) # ...далее заносим индекс начала и конца блока, не забывая про его первую строку...
            layout[deep - 1] = 0 #  ...после очищаем ячейку вложенности...
            deep -= 1 # ...и уменьшаем глубину вложенности
            if deep == -1:
                print('Глубина ушла в минус! Проверьте End на этой строке: ', j1)
                #print(indexs[index])
                return j1
    
def make_file_good(path_read, path_write):
    '''
    Читаем построчно первый файл, обрабатываем строку и заносим её во второй файл, всё просто!
    path_read - откуда читаем
    path_write - куда заносим
    '''
    with open(path_read, 'r', encoding='utf-8') as rf:
        with open(path_write, 'w', encoding='utf-8') as wf:
            for line in rf.readlines():
                gline = good_string(line)
                print(gline, file=wf)
    
# def isObjectReal(object, text, type=""):
#     for data in text:
#         if object in data[2]:
#             print("Первый пункт")
#             gstr = good_string(data[2])
#             fn = r'\b' + object + r'\b\s?'
#             if re.search(fn, gstr):
#                 print("Объект существует!")
#                 return 1
    
#     print("Объект не был найден! Проверьте правильность написания объекта, его вида (если есть) и существует ли он в принципе!")
#     return 0
    
def subFind(object, type):
    '''
    Находим объект, после чего находим его вложения и делаем return
    '''
    
    res = []
    f = 0
    x = -1
    remember = -1
    for i, data in enumerate(indexs[type]):
        if f == 1:
            if data[0] >= x:
                break
            else:
                res.append(data)
    
            
        if object in data[2].split():
            f = 1
            x = data[1]
            remember = data[0]
    
    return (remember, res)
    
    
def searchDeps(object, text, type, deps):
    '''
    Даёшь функции кусок текста и сигнатуры (deps), по которым она ищет
    
    
    object - Имя объекта
    text - Кусок кода, где ищем зависимости
    type - Чё у нас сейчас в виде объекта (В сокращении)
    deps - Словарь зависимостей
    
    Выход - Список зависимых объектов
    '''
    
    if object.lower() == 'none' or object == '':
        return 0
    
    All_Deps[type].remove(object)
    
    gtext = good_list_string(text)
    
    if type != 'FX' and type != 'Object' and type != 'CBTN':
        for key, val in deps.items():
            for dep in val:
                for gstr in gtext:
                    if dep in gstr and re.match(r'\b' + dep + r'\b' + r'\s*=', gstr):
                        ln = gstr.split()
    
                        if 'Rider' in dep:
    
                            if key == "CSET":
                                All_Deps[key].append(ln[-2])
                            elif key == "Object":
                                All_Deps[key].append(ln[2])
                        
                        elif 'ModelNames' in dep or 'Sounds' in dep:
                            All_Deps[key].extend(ln[2:])
    
                        elif 'FXList' in dep and ':' in gstr:
                            add = ln[-1]
                            add = add[add.rfind(':')+1:]
    
                            All_Deps[key].extend(add)
    
                        elif 'ParticleSystem' in dep and ':' in gstr:
                            add = ln[-1]
                            add = add[add.rfind(':')+1:]
    
                            All_Deps[key].extend(add)
    
                        elif 'ScatterRadiusUpgrade' in dep:
                            All_Deps[key].append(ln[-2])
                        
                        else:
                            All_Deps[key].append(ln[-1])
    
    elif type == 'FX':
        remember, t_indexs = subFind(object, 'FX')
        if not t_indexs: return 0
    
        for key, val in deps.items():
            for dep in val:
                for line in t_indexs:
                    if dep not in line[2]: continue
                    buf = gtext[line[0] - remember:line[1] - remember]
                    
    
                    for gstr in buf:
                        if 'Name' in gstr and re.match(r'\b' + 'Name' + r'\b' + r'\s*=', gstr):
                            ln = gstr.split()
                            All_Deps[key].append(ln[-1])
    elif type == 'Object':
        for key, val in deps.items():
            for dep in val:
                for gstr in gtext:
                    if dep in gstr and re.match(r'\b' + dep + r'\b' + r'\s*=', gstr):
                        ln = gstr.split()
                        if 'Rider' in dep:
    
                            if key == "CSET":
                                All_Deps[key].append(ln[-2])
                            elif key == "Object":
                                All_Deps[key].append(ln[2])
                        
                        elif 'ModelNames' in dep or 'Sounds' in dep or 'Locomotor' in dep:
                            ln_sr = ln[3:]
                            All_Deps[key].extend(ln_sr)
    
                        elif 'BuildVariations' in dep:
                            All_Deps[key].extend(ln[2:])
                        
                        elif 'UpgradeOCL' in dep or 'RevealLevel' in dep:
                            if key == 'Science':
                                All_Deps[key].append(ln[-2])
                            elif key == 'OCL':
                                All_Deps[key].append(ln[-1])
                        
                        else:
                            All_Deps[key].append(ln[-1])
    
                    elif dep == 'ObjectReskin' and dep in gstr and re.match(r'\b' + dep + r'\b' + r'\s*', gstr):
                        All_Deps[key].append(ln[-1])
    elif type == 'CBTN':
        for key, val in deps.items():
            for dep in val:
                for gstr in gtext:
                    if dep in gstr and re.match(r'\b' + dep + r'\b' + r'\s*=', gstr):
                        ln = gstr.split()
                        
                        if 'ModelNames' in dep or 'Science' in dep:
                            All_Deps[key].extend(ln[2:])
                            
                        else:
                            All_Deps[key].append(ln[-1])      
    
    
    
def isValidType(s):
    return s in ['Object', 'FX', 'OCL', 'Armor', 'CBTN', 'CSET', 'Locomotor', 'Particle', 'Science', 'Audio', 'Special', 'Upgrade', 'Weapon', 'Image']
    
def clear_files():
    for i in ['Object', 'FX', 'OCL', 'Armor', 'CBTN', 'CSET', 'Locomotor', 'Particle', 'Science', 'Audio', 'Special', 'Upgrade', 'Weapon', 'Image']:
        t_path = MAIN_PATH_TO / '.Editor' / (i + '.ini')
        t_path.parent.mkdir(parents=True, exist_ok=True)
        with open(t_path, 'wb'):
            pass
    
def clear_folder(folder_path):
    for item in Path(folder_path).iterdir():
        if 'this' in item.stem:
            continue
    
        if item.is_file(): item.unlink()
        else: item.rmdir()
    
def generateCBTN(object):
    text = [f'CommandButton Command_Construct{object}\n',
    '   Command       = UNIT_BUILD\n',
    f'   Object        = {object}\n',
    f'   TextLabel     = WMD:{object}\n',
    '   ButtonImage = None\n',
    '   ButtonBorderType        = BUILD\n',
    f'   DescriptLabel           = WMD:{object}if\n',
'End\n']
    
    img = ''
    for i, val in enumerate(All_Texts['CBTN']):
        if object in val.split():
            c = 1
            while True:
                if 'ButtonImage' in All_Texts['CBTN'][i + c]:
                    img = All_Texts['CBTN'][i + c].split()[-1]
                    break
                c += 1
            break
    
    if img != '':
        for i, val in enumerate(text):
            if 'ButtonImage' in val:
                text[i] = f'   ButtonImage   = {img}\n'
    else:
        print('Картинка для CommandButton-а пустая! Проверьте насколько всё правильно работает в коде')
    
    command = ''
    for i, val in enumerate(All_Texts['CBTN']):
        if object in val.split():
            c = -1
            while True:
                if 'Command' in All_Texts['CBTN'][i + c] and '=' in All_Texts['CBTN'][i + c]:
                    command = All_Texts['CBTN'][i + c].split()[-1]
                    break
                c += 1
            break
    
    if command != '':
        for i, val in enumerate(text):
            if 'Command' in val and '=' in val:
                text[i] = f'   Command   = {command}\n'
    else:
        print('Command для CommandButton-а пустой! Проверьте насколько всё правильно работает в коде')
    
    return text
    
    
def parserW3D(filepath, mode = 0):
    '''
    Парсер W3D на наличие текстур
    
    filepath - Путь к файлу
    Выход - Список текстур
    '''
    
    with open(filepath, 'rb') as f:
        data = f.read()
    
    textures = []
    seen = set()
    
    # Сигнатура чанка W3D_CHUNK_TEXTURE_NAME
    signature = b'\x0F\x00\x00\x00'
    
    idx = 0
    while True:
        # Ищем следующее вхождение сигнатуры
        idx = data.find(signature, idx)
        if idx == -1:
            break
        
        # Проверяем, хватает ли места для чтения заголовка чанка (8 байт)
        if idx + 8 <= len(data):
            # Читаем размер чанка
            chunk_size = struct.unpack_from('<I', data, idx + 4)[0]
            
            # Разумные пределы для размера строки с именем текстуры (от 9 до 512 байт)
            if 8 < chunk_size < 512:
                payload_start = idx + 8
                
                # W3D имеет особенность: размер чанка может включать или не включать 8-байтный заголовок.
                # Проверяем оба варианта интерпретации, чтобы гарантированно найти строку.
                end_incl = idx + chunk_size
                end_excl = idx + 8 + chunk_size
                
                name_bytes = b''
                for end_pos in (end_incl, end_excl):
                    if end_pos <= len(data):
                        chunk_data = data[payload_start:end_pos]
                        null_idx = chunk_data.find(b'\x00')
                        if null_idx != -1:
                            name_bytes = chunk_data[:null_idx]
                            break
                
                # Если строка найдена, проверяем её на валидность
                if name_bytes:
                    try:
                        name = name_bytes.decode('ascii')
                        # Имя текстуры должно быть печатаемым и содержать точку (расширение)
                        if name.isprintable() and '.' in name and name not in seen:
                            seen.add(name)
                            textures.append(name)
                    except UnicodeDecodeError:
                        pass
        idx += 1
    
    # === FallBack метод ===
    # Если по сигнатуре ничего не найдено (например, файл модифицирован или сжат),
    # используем регулярное выражение для поиска путей к текстурам в бинарном мусоре.
    if not textures or mode == 1:
        pattern = rb'[\w\-\\/.]+\.(?:tga|dds|bmp|jpg|png|TGA|DDS|BMP|JPG|PNG)'
        matches = re.findall(pattern, data)
        for match in matches:
            try:
                name = match.decode('ascii')
                if name not in seen:
                    seen.add(name)
                    textures.append(name)
            except UnicodeDecodeError:
                pass
                
    return textures
    
def clear_duplicate():
    for key in All_Deps.keys():
        All_Deps[key] = list(set(All_Deps[key]))
    
    
layout = [] # Буфер для хранения начал блоков
for i in range(10): # Всего буфер рассчитан на глубину в 10 блоков (этого более чем предостаточно)
    layout.append(0)
    
create_big_file(MAIN_PATH_TO)
create_big_file(MAIN_PATH_FROM)
    
# ======================================================
# Чтение .ini + одноимённой папки (только для нужных)
    
# Папки, которые НУЖНО проверять при загрузке .ini
FOLDERS_TO_CHECK = {'FXList', 'ParticleSystem', 'SoundEffects'}
    
def loadINIWithFolder(base_path, ini_name, dict_key, target_dict, apply_good_list=False):
    '''
    Читает .ini файл. Если имя файла (без расширения) входит в FOLDERS_TO_CHECK
    и рядом существует одноимённая папка — читает все файлы из неё и добавляет
    в тот же ключ словаря.
    '''
    
    base = Path(base_path)
    ini_path = base / ini_name
    
    if dict_key not in target_dict:
        target_dict[dict_key] = []
    
    # Читаем основной .ini файл
    if ini_path.exists():
        with open(ini_path, 'r', encoding='utf-8', errors='replace') as f:
            lines = f.readlines()
            if apply_good_list:
                lines = good_list_string(lines)
            target_dict[dict_key].extend(lines)
    else:
        print(f'[ВНИМАНИЕ] Файл не найден: {ini_path}')
    
    # Проверяем одноимённую папку (только если она в списке FOLDERS_TO_CHECK)
    folder_name = Path(ini_name).stem  # "FXList.ini" => "FXList"
    if folder_name in FOLDERS_TO_CHECK:
        folder_path = base / folder_name
        if folder_path.is_dir():
            print(f'    => Найдена папка "{folder_name}", читаю файлы из неё...')
            for file_path in sorted(folder_path.iterdir()):
                if file_path.is_file():
                    with open(file_path, 'r', encoding='utf-8', errors='replace') as f:
                        add_lines = f.readlines()
                        if apply_good_list:
                            add_lines = good_list_string(add_lines)
                        target_dict[dict_key].extend(add_lines)
            print(f'    => Файлы из папки "{folder_name}" загружены')
    
# ---------------------------------------
# Загрузка MAIN_PATH_FROM (без good_list_string)
# ---------------------------------------
    
print('Загрузка данных из модификации (MAIN_PATH_FROM)...')
    
loadINIWithFolder(MAIN_PATH_FROM, '.Editor/this_Object.ini', 'Object', All_Texts)
print('Объекты были занесены в оперативную память')
    
loadINIWithFolder(MAIN_PATH_FROM, 'Armor.ini', 'Armor', All_Texts)
print('Броня была занесена в оперативную память')
    
loadINIWithFolder(MAIN_PATH_FROM, 'CommandButton.ini', 'CBTN', All_Texts)
print('КоммандБаттоны были занесены в оперативную память')
    
loadINIWithFolder(MAIN_PATH_FROM, 'CommandSet.ini', 'CSET', All_Texts)
print('КоммандСеты были занесены в оперативную память')
    
loadINIWithFolder(MAIN_PATH_FROM, 'FXList.ini', 'FX', All_Texts)
print('Эффекты были занесены в оперативную память')
    
loadINIWithFolder(MAIN_PATH_FROM, 'Locomotor.ini', 'Locomotor', All_Texts)
print('Моторы были занесены в оперативную память')
    
loadINIWithFolder(MAIN_PATH_FROM, 'ObjectCreationList.ini', 'OCL', All_Texts)
print('OCL-лки были занесены в оперативную память')
    
loadINIWithFolder(MAIN_PATH_FROM, 'ParticleSystem.ini', 'Particle', All_Texts)
print('Партиклы были занесены в оперативную память')
    
loadINIWithFolder(MAIN_PATH_FROM, 'Science.ini', 'Science', All_Texts)
print('Исследования были занесены в оперативную память')
    
# Audio: SoundEffects + Voice (оба в один ключ)
loadINIWithFolder(MAIN_PATH_FROM, 'SoundEffects.ini', 'Audio', All_Texts)
loadINIWithFolder(MAIN_PATH_FROM, 'Voice.ini', 'Audio', All_Texts)
print('Звуки были занесены в оперативную память')
    
loadINIWithFolder(MAIN_PATH_FROM, 'SpecialPower.ini', 'Special', All_Texts)
print('Спешалы были занесены в оперативную память')
    
loadINIWithFolder(MAIN_PATH_FROM, 'Upgrade.ini', 'Upgrade', All_Texts)
print('Апгрейды были занесены в оперативную память')
    
loadINIWithFolder(MAIN_PATH_FROM, 'Weapon.ini', 'Weapon', All_Texts)
print('Оружия были занесены в оперативную память')
    
loadINIWithFolder(MAIN_PATH_FROM, '.Editor/this_Image.ini', 'Image', All_Texts)
print('Картинки были занесены в оперативную память')
    
# ---------------------------------------
# Загрузка MAIN_PATH_TO (с good_list_string)
# ---------------------------------------
    
print('\nЗагрузка данных из WmD (MAIN_PATH_TO)...')
    
loadINIWithFolder(MAIN_PATH_TO, '.Editor/this_Object.ini', 'Object', All_Texts_WmD, True)
print('Объекты были занесены в оперативную память')
    
loadINIWithFolder(MAIN_PATH_TO, 'Armor.ini', 'Armor', All_Texts_WmD, True)
print('Броня была занесена в оперативную память')
    
loadINIWithFolder(MAIN_PATH_TO, 'CommandButton.ini', 'CBTN', All_Texts_WmD, True)
print('КоммандБаттоны были занесены в оперативную память')
    
loadINIWithFolder(MAIN_PATH_TO, 'CommandSet.ini', 'CSET', All_Texts_WmD, True)
print('КоммандСеты были занесены в оперативную память')
    
loadINIWithFolder(MAIN_PATH_TO, 'FXList.ini', 'FX', All_Texts_WmD, True)
print('Эффекты были занесены в оперативную память')
    
loadINIWithFolder(MAIN_PATH_TO, 'Locomotor.ini', 'Locomotor', All_Texts_WmD, True)
print('Моторы были занесены в оперативную память')
    
loadINIWithFolder(MAIN_PATH_TO, 'ObjectCreationList.ini', 'OCL', All_Texts_WmD, True)
print('OCL-лки были занесены в оперативную память')
    
loadINIWithFolder(MAIN_PATH_TO, 'ParticleSystem.ini', 'Particle', All_Texts_WmD, True)
print('Партиклы были занесены в оперативную память')
    
loadINIWithFolder(MAIN_PATH_TO, 'Science.ini', 'Science', All_Texts_WmD, True)
print('Исследования были занесены в оперативную память')
    
# Audio: SoundEffects + Voice
loadINIWithFolder(MAIN_PATH_TO, 'SoundEffects.ini', 'Audio', All_Texts_WmD, True)
loadINIWithFolder(MAIN_PATH_TO, 'Voice.ini', 'Audio', All_Texts_WmD, True)
print('Звуки были занесены в оперативную память')
    
loadINIWithFolder(MAIN_PATH_TO, 'SpecialPower.ini', 'Special', All_Texts_WmD, True)
print('Спешалы были занесены в оперативную память')
    
loadINIWithFolder(MAIN_PATH_TO, 'Upgrade.ini', 'Upgrade', All_Texts_WmD, True)
print('Апгрейды были занесены в оперативную память')
    
loadINIWithFolder(MAIN_PATH_TO, 'Weapon.ini', 'Weapon', All_Texts_WmD, True)
print('Оружия были занесены в оперативную память')
    
loadINIWithFolder(MAIN_PATH_TO, '.Editor/this_Image.ini', 'Image', All_Texts_WmD, True)
print('Картинки были занесены в оперативную память')
    
# =============================================================================================
    
    
    
print('Программа начала свою работу')
input('нажмите enter для продолжения')
    
print('Парсим все нужные файлы...')
parsing_multi_layout(All_Texts['Object'], WORDS_OBJECT1, WORDS_OBJECT2, 'Object')
indexs['Object'] = sorted(indexs['Object'])
print("Завершили парсить объекты")
    
parsing_multi_layout(All_Texts['FX'], WORDS_FX, [], 'FX')
indexs['FX'] = sorted(indexs['FX'])
print("Завершили парсить эффекты")
    
parsing_multi_layout(All_Texts['OCL'], WORDS_OCL, [], 'OCL')
indexs['OCL'] = sorted(indexs['OCL'])
print("Завершили парсить OCL-лки")
    
parsing_single_layout(All_Texts['Armor'], WORD_ARMOR, 'Armor', 1)
indexs['Armor'] = sorted(indexs['Armor'])
print("Завершили парсинг брони")
    
parsing_single_layout(All_Texts['CBTN'], WORD_CBTN, 'CBTN', 1)
indexs['CBTN'] = sorted(indexs['CBTN'])
print("Завершили парсить КоммандБатоны")
    
parsing_single_layout(All_Texts['CSET'], WORD_CSET, 'CSET', 1)
indexs['CSET'] = sorted(indexs['CSET'])
print("Завершили парсить КоммандСеты")
    
parsing_single_layout(All_Texts['Locomotor'], WORD_LOCOMOTOR, 'Locomotor', 1)
indexs['Locomotor'] = sorted(indexs['Locomotor'])
print("Завершили парсить моторы")
    
parsing_single_layout(All_Texts['Particle'], WORD_PARTICLE, 'Particle', 1)
indexs['Particle'] = sorted(indexs['Particle'])
print("Завершили парсить партиклы")
    
parsing_single_layout(All_Texts['Science'], WORD_SCIENCE, 'Science', 1)
indexs['Science'] = sorted(indexs['Science'])
print("Завершили парсить исследования")
    
parsing_multi_layout(All_Texts['Audio'], WORDS_AUDIO, [], 'Audio')
indexs['Audio'] = sorted(indexs['Audio'])
print("Завершили парсить аудио")
    
parsing_single_layout(All_Texts['Special'], WORD_SPECIAL, 'Special', 1)
indexs['Special'] = sorted(indexs['Special'])
print("Завершили парсить спешалы")
    
parsing_single_layout(All_Texts['Upgrade'], WORD_UPGRADE, 'Upgrade', 1)
indexs['Upgrade'] = sorted(indexs['Upgrade'])
print("Завершили парсить апгрейды")
    
parsing_single_layout(All_Texts['Weapon'], WORD_WEAPON, 'Weapon', 1)
indexs['Weapon'] = sorted(indexs['Weapon'])
print("Завершили парсить оружие")
    
parsing_single_layout(All_Texts['Image'], WORD_IMAGE, 'Image', 1)
indexs['Image'] = sorted(indexs['Image'])
print("Завершили парсить картинки")
    
print('Парсинг закончен!\n')
    
input('Нажмите Enter, чтобы продолжить')
    
Buf_Texts_WmD = {
    'Object':       [],
    'FX':           [],
    'OCL':          [],
    'Armor':        [],
    'CBTN':         [],
    'CSET':         [],
    'Locomotor':    [],
    'Particle':     [],
    'Science':      [],
    'Audio':        [],
    'Special':      [],
    'Upgrade':      [],
    'Weapon':       [],
    'Image' :       [],
    'Model' :       [],
    'Sound':        [],
    'Mapped':       []
}
    
clear_folder(Path(MAIN_PATH_TO) / '.Editor')
clear_files()
    
while True:
    clear_screen()
    print('...... Менюшка :3 ......')
    print('1. Вывод парсера')
    print('2. Перенести объект')
    print('3. Скопировать файлы в папку WmD (использовать ТОЛЬКО после "Перенести объект")')
    print('0. Выйти')
    menu = input('>>> ')
    
    if menu == '1':
        t = input("введите, какой парсинг вы хотите вывести: ")
        if not isValidType(t):
            continue
    
        for data in indexs[t]:
            print(data)
        print('\n')
        input('Нажмите Enter, чтобы продолжить')
    
    elif menu == '2':
    
        print('Напомню пути, которые прописаны прямо сейчас:')
        print(f'Путь к WmD: {MAIN_PATH_TO}')
        print(f'Путь к другой модификации: {MAIN_PATH_FROM}')
        print()
        print('В текущей версии пути меняются только через сам файл (в ручную)')
        print('''Также в этой версии всё работает в полу-автомате: в папке .Editor появятся нужные файлы со всеми объектами,
которые нужно перенести к себе модификацию. Сделано это с целью отладки процесса, в следующих обновах будет
возможность выбора между автоматом и полу-автоматом\n''')
    
        choice_obj  = input('Впишите имя объекта, который вы хотите перенести (например "RussiaBM21"): ')
        choice_type = input('''Впишите тип объекта (в сокращении)
При пустом выборе будет выбран вариант по-умолчанию ("Object"): ''')

        # @ В разработке
        #
        # choice_mode = input('''Нужно ли переносить все объекты как в первый раз? Ко всем объектам добавится ваша предписка\nВНИМАНИЕ: может вызвать головную боль для модификации, советуем сначала проверить с выключенным модификатором\n1 - Включить модификатор\t\t0 - Выключить модификатор ''')
        # choice_mode_pref = ''
        # if choice_mode == '1':
        #     while True:
        #         choice_mode_pref = input('Введите желаемый префикс (на латинице): ')
        #         if not bool(re.search('[а-яА-ЯёЁ]', choice_mode_pref)):
        #             break
        
    
        if not isValidType(choice_type):
            choice_type = 'Object'
        
        All_Deps[choice_type].append(choice_obj)
        d = True
    
        if choice_type == 'Object':
            text = generateCBTN(choice_obj)
            with open(MAIN_PATH_TO / '.Editor' / 'CommandButton.ini', 'a') as f:
                f.writelines(text)
            searchDeps('', text, 'CBTN', DEPS_FOR['CBTN'])
    
        while d:
            d = False
            for key, value in All_Deps.items():
                for dep in value:
    
                    if dep.lower() == 'none':
                        print(f'Очередной None у {key}, убираю его')
                        All_Deps[key].remove(dep)
                        continue
                    
                    if key == 'Object':
                        stroka = f'ObjectReskin {dep}'
                        if stroka in All_Texts_WmD[key] or stroka in Buf_Texts_WmD[key]:
                            print(f'{dep} уже есть в WmD! Удаляю лишнюю зависимость')
                            All_Deps[key].remove(dep)
                            continue
                    stroka = f'{REDUCT_TO_FULL[key]} {dep}'
                    if stroka in All_Texts_WmD[key] or stroka in Buf_Texts_WmD[key]:
                        print(f'{dep} уже есть в WmD! Удаляю лишнюю зависимость')
                        All_Deps[key].remove(dep)
                        continue
    
    
                    d = True
                    piece_text = ''
                    for ind in indexs[key]:
                        if dep in ind[2].split():
                            piece_text = All_Texts[key][ind[0] - 1:ind[1]]
                            break
                    if piece_text == '':
                        if key == 'Model':
                            list_file = (Path(MAIN_PATH_FROM).parents[1] / 'Art' / 'W3D').rglob('*.W3D')
                            for i in list_file:
                                if dep.lower() == i.stem.lower():
                                    t_f = ''
                                    with open(i, 'rb') as f:
                                        t_f = f.read()
                                    with open(MAIN_PATH_TO / '.Editor/' / i.name, 'wb') as f:
                                        f.write(t_f)
    
                                    pars_tex = parserW3D(i, 1)
                                    pars_tex = [Path(i).stem for i in pars_tex]
    
                                    list_tex = chain((Path(MAIN_PATH_FROM).parents[1] / 'Art' / 'Textures').rglob('*'), (Path(MAIN_PATH_FROM).parent / 'English' / 'Art' / 'Textures').rglob('*'))
                                    for j in list_tex:
                                        for k in pars_tex:
                                            if k.lower() == j.stem.lower():
                                                t_f = ''
                                                with open(j, 'rb') as f:
                                                    t_f = f.read()
                                                with open(MAIN_PATH_TO / '.Editor' / j.name, 'wb') as f:
                                                    f.write(t_f)
    
                                    break
    
                            print(f'Файл модели {dep} был обработан!')
                            All_Deps[key].remove(dep)
                            continue
    
                        elif key == 'Sound':
                            list_file = (Path(MAIN_PATH_FROM).parent / 'Audio').rglob('*')
                            for i in list_file:
                                if i.suffix.lower() == '.wav' and dep.lower() == i.stem.lower():
                                    t_f = ''
                                    with open(i, 'rb') as f:
                                        t_f = f.read()
                                    with open(MAIN_PATH_TO / '.Editor' / i.name, 'wb') as f:
                                        f.write(t_f)
    
                                    break
                            print(f'Файл звука {dep} был обработан!')
                            All_Deps[key].remove(dep)
                            continue
    
                        elif key == 'Mapped':
                            list_tex = (Path(MAIN_PATH_FROM).parents[1] / 'Art' / 'Textures').rglob('*')
                            t_f = ''
                            for i in list_tex:
                                if dep.lower() == i.name.lower():
                                    t_f = ''
                                    with open(i, 'rb') as f:
                                        t_f = f.read()
                                    with open(MAIN_PATH_TO / '.Editor' / i.name, 'wb') as f:
                                        f.write(t_f)
                                    break
    
                            list_tex = (Path(MAIN_PATH_FROM).parent / 'English' / 'Art' / 'Textures').rglob('*')
                            for i in list_tex:
                                if dep.lower() == i.name.lower():
                                    t_f = ''
                                    with open(i, 'rb') as f:
                                        t_f = f.read()
                                    with open(MAIN_PATH_TO / '.Editor' / i.name, 'wb') as f:
                                        f.write(t_f)
                                    break
    
                            print(f'Файл картинки {dep} был обработан!')
                            All_Deps[key].remove(dep)
                            continue
                        
                        print('!!!пиздец!!!', key, dep, value)
                        All_Deps[key].remove(dep)
                        continue
    
                    t_path = Path(MAIN_PATH_TO / '.Editor' / (REDUCT_TO_FULL[key] + '.ini'))
                    t_path.parent.mkdir(parents=True, exist_ok=True)
                    Buf_Texts_WmD[key].extend(good_list_string(piece_text))
    
                    with open(t_path, 'a', encoding='utf-8') as f:
                        f.write(''.join(piece_text))
                        f.write('\n')
                    
                    searchDeps(dep, piece_text, key, DEPS_FOR[key])
                    
                    if dep == '=':
                        pass
    
                    print(f'Добавлен {dep} в файл {key}.ini')
                    clear_duplicate()
    
        list_files = Path(MAIN_PATH_TO / '.Editor/').rglob('*.ini')
        for i in list_files:
            if i.stat().st_size == 0:
                i.unlink()
    
    elif menu == '3':
        print('Функция является экспериментальной и может сломать текущий билд WmD')
        print('Убедитесь, что вы сделали бэкапп текущего рабочего билда')
        print()
        input('Нажмите Enter, если вы принимаете на себя все риски экспериментальной функции, иначе закройте программу через Ctrl+C')
    
        try:
            with open(Path(MAIN_PATH_TO) / 'Object' / 'editor_Object.ini', 'a', encoding='utf-8') as f1:
                with open(Path(MAIN_PATH_TO) / '.Editor' / 'Object.ini', 'r', errors='replace') as f2:
                    text = f2.read()
                    f1.write('\n' + text + '\n')
        except:
            print('Что-то сломалось при переносе Объект-Объект. Так и задумано?')
    
    
        try:
            with open(Path(MAIN_PATH_TO) / 'MappedImages' / 'TextureSize_512' /  'editor_Icon.ini', 'a', encoding='utf-8') as f1:
                with open(Path(MAIN_PATH_TO) / '.Editor' / 'MappedImage.ini', 'r', errors='replace') as f2:
                    text = f2.read()
                    f1.write('\n' + text + '\n')
        except:
            print('Что-то сломалось при переносе Картинки-Картинки. Так и задумано?')
    
        for i in ['FX', 'OCL', 'Armor', 'CBTN', 'CSET', 'Locomotor', 'Particle', 'Science', 'Audio', 'Special', 'Upgrade', 'Weapon']:
            full = REDUCT_TO_FULL[i]
            checkpath = Path(MAIN_PATH_TO) / '.Editor' / f'{full}.ini'
            
            if not checkpath.is_file():
                continue
    
            full = ('SoundEffects' if i == 'Audio' else full)
            with open(Path(MAIN_PATH_TO) / f'{full}.ini', 'a', encoding='utf-8') as f1:
                with open(checkpath, 'r', errors='replace') as f2:
                    text = f2.read()
                    f1.write('\n' + text + '\n')
        
        for i in (MAIN_PATH_TO / '.Editor').rglob("*.w3d"):
            with open(i, 'rb') as f1:
                with open(MAIN_PATH_TO.parents[1] / 'Art' / 'W3D' / i.name, 'wb') as f2:
                    text = f1.read()
                    f2.write(text)
        
    
        for i in (MAIN_PATH_TO / '.Editor').rglob("*.tga"):
            with open(i, 'rb') as f1:
                with open(MAIN_PATH_TO.parents[1] / 'Art' / 'Textures' / i.name, 'wb') as f2:
                    text = f1.read()
                    f2.write(text)
        for i in (MAIN_PATH_TO / '.Editor').rglob("*.dds"):
            with open(i, 'rb') as f1:
                with open(MAIN_PATH_TO.parents[1] / 'Art' / 'Textures' / i.name, 'wb') as f2:
                    text = f1.read()
                    f2.write(text)
    
    
        for i in (MAIN_PATH_TO / '.Editor').rglob("*.wav"):
            with open(i, 'rb') as f1:
                with open(MAIN_PATH_TO.parent / 'Audio' / 'Sounds' / i.name, 'wb') as f2:
                    text = f1.read()
                    f2.write(text)
    
        create_big_file(MAIN_PATH_TO)
        create_big_file(MAIN_PATH_FROM)
    
    
    elif menu == '0':
        break
    
print('Программа закончила свою работу')