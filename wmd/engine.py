"""Движок WmD Editor: загрузка модов, парсинг, перенос и применение.

Логика парсинга и поиска зависимостей перенесена из main.py с сохранением
поведения (см. SPEC.md); глобальное состояние main.py заменено классом Engine.
"""

from __future__ import annotations

import re
import shutil
import struct
from collections import deque
from dataclasses import dataclass, field
from pathlib import Path
from typing import Callable

from . import backups as backups_mod
from .constants import (
    DEFAULT_TYPE,
    DEPS_FOR,
    REDUCT_TO_FULL,
    VALID_TYPES,
    WORD_ARMOR,
    WORD_CBTN,
    WORD_CSET,
    WORD_IMAGE,
    WORD_LOCOMOTOR,
    WORD_PARTICLE,
    WORD_SCIENCE,
    WORD_SPECIAL,
    WORD_UPGRADE,
    WORD_WEAPON,
    WORDS_AUDIO,
    WORDS_FX,
    WORDS_OBJECT1,
    WORDS_OBJECT2,
    WORDS_OCL,
)
from .staging import clear_staging
from .textutil import good_list_string, good_string

LogFn = Callable[[str], None]


def _noop_log(_message: str) -> None:
    pass


class EngineError(Exception):
    """Базовая ошибка движка с понятным пользователю текстом."""


class LoadError(EngineError):
    pass


class TransferError(EngineError):
    pass


class ApplyError(EngineError):
    pass


class BackupError(ApplyError):
    pass


class NothingToApply(EngineError):
    pass


@dataclass
class LoadStats:
    warnings: list[str] = field(default_factory=list)
    index_counts: dict[str, int] = field(default_factory=dict)


@dataclass
class TransferResult:
    added: list[tuple[str, str]] = field(default_factory=list)
    skipped: list[tuple[str, str]] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)


@dataclass
class ApplyResult:
    archive: Path
    ini_files: list[Path] = field(default_factory=list)
    asset_files: list[Path] = field(default_factory=list)


# --------------------------------------------------------------------------
# Парсинг блоков (порт parsing_single_layout / parsing_multi_layout)
# --------------------------------------------------------------------------


def _parse_single(text: list[str], keyword: str, mode: int = 0) -> tuple[list[list], list[str]]:
    blocks: list[list] = []
    warnings: list[str] = []
    stack: list[int] = []
    fn1 = r"\b" + keyword + r"[\s*]"
    fn2 = r"\b" + keyword + r"[ ]?=[ ]?"

    for j1, j2 in enumerate(text, 1):
        good_str = good_string(j2)
        if (mode != 2 and re.match(fn1, good_str) and "=" not in good_str) or (
            mode != 1 and re.match(fn2, good_str)
        ):
            stack.append(j1)
        if good_str.lower() == "end":
            if not stack:
                warnings.append(f"Лишний End в блоке {keyword} на строке {j1}")
                continue
            start = stack.pop()
            string = good_string(text[start - 1])
            blocks.append([start, j1, string])
    return sorted(blocks), warnings


def _parse_multi(
    text: list[str], keywords1: list[str], keywords2: list[str]
) -> tuple[list[list], list[str]]:
    blocks: list[list] = []
    warnings: list[str] = []
    stack: list[int] = []

    for j1, j2 in enumerate(text, 1):
        good_str = good_string(j2)
        if "=" not in good_str:
            for keyword in keywords1:
                if keyword not in good_str:
                    continue
                if re.match(r"\b" + re.escape(keyword) + r"\b\s?", good_str):
                    stack.append(j1)
                    break
        else:
            for keyword in keywords2:
                if keyword not in good_str:
                    continue
                if re.match(r"\b" + re.escape(keyword) + r"[ ]?=[ ]?", good_str):
                    stack.append(j1)
                    break

        if good_str.lower() == "end":
            if not stack:
                warnings.append(f"Лишний End на строке {j1}")
                continue
            start = stack.pop()
            string = good_string(text[start - 1])
            blocks.append([start, j1, string])
    return sorted(blocks), warnings


# --------------------------------------------------------------------------
# W3D (порт parserW3D)
# --------------------------------------------------------------------------


def parser_w3d(filepath: Path, mode: int = 0) -> list[str]:
    """Ищет имена текстур в W3D-файле (как parserW3D в main.py)."""
    with open(filepath, "rb") as fh:
        data = fh.read()

    textures: list[str] = []
    seen: set[str] = set()
    signature = b"\x0f\x00\x00\x00"

    idx = 0
    while True:
        idx = data.find(signature, idx)
        if idx == -1:
            break
        if idx + 8 <= len(data):
            chunk_size = struct.unpack_from("<I", data, idx + 4)[0]
            if 8 < chunk_size < 512:
                payload_start = idx + 8
                end_incl = idx + chunk_size
                end_excl = idx + 8 + chunk_size
                name_bytes = b""
                for end_pos in (end_incl, end_excl):
                    if end_pos <= len(data):
                        chunk_data = data[payload_start:end_pos]
                        null_idx = chunk_data.find(b"\x00")
                        if null_idx != -1:
                            name_bytes = chunk_data[:null_idx]
                            break
                if name_bytes:
                    try:
                        name = name_bytes.decode("ascii")
                        if name.isprintable() and "." in name and name not in seen:
                            seen.add(name)
                            textures.append(name)
                    except UnicodeDecodeError:
                        pass
        idx += 1

    if not textures or mode == 1:
        pattern = rb"[\w\-\\/.]+\.(?:tga|dds|bmp|jpg|png|TGA|DDS|BMP|JPG|PNG)"
        for match in re.findall(pattern, data):
            try:
                name = match.decode("ascii")
                if name not in seen:
                    seen.add(name)
                    textures.append(name)
            except UnicodeDecodeError:
                pass

    return textures


# --------------------------------------------------------------------------
# Движок
# --------------------------------------------------------------------------


class Engine:
    def __init__(
        self,
        source_ini: Path,
        target_ini: Path,
        backups_dir: Path | None = None,
    ) -> None:
        self.source_ini = Path(source_ini)
        self.target_ini = Path(target_ini)
        self.backups_dir = (
            Path(backups_dir) if backups_dir is not None else backups_mod.default_backups_dir()
        )
        self.stage_dir = self.target_ini / ".Editor"

        self.source_texts: dict[str, list[str]] = {}
        self.target_texts: dict[str, list[str]] = {}
        self.source_indexs: dict[str, list[list]] = {}
        self._source_tokens: dict[str, set[str]] = {}
        self._loaded = False

        self.accepted: set[tuple[str, str]] = set()
        self.pending: deque[tuple[str, str]] = deque()

    # ---------------------------- свойства ----------------------------

    @property
    def loaded(self) -> bool:
        return self._loaded

    @property
    def source_mod_root(self) -> Path:
        return self.source_ini.parents[1]

    @property
    def target_mod_root(self) -> Path:
        return self.target_ini.parents[1]

    def has_staged_data(self) -> bool:
        if not self.stage_dir.is_dir():
            return False
        return any(p.is_file() for p in self.stage_dir.rglob("*"))

    def reset_session_state(self) -> None:
        """Сбрасывает очередь/накопленные в памяти пометки (без удаления .Editor)."""
        self.accepted = set()
        self.pending = deque()

    def discard_staged(self) -> None:
        """Сбрасывает очередь и очищает .Editor (при смене путей, закрытии и т.п.)."""
        self.reset_session_state()
        clear_staging(self.stage_dir)

    # ----------------------------- загрузка ----------------------------

    def load(self, log: LogFn | None = None) -> LoadStats:
        log = log or _noop_log
        warnings: list[str] = []

        for label, path in (("Откуда", self.source_ini), ("Куда", self.target_ini)):
            if not path.is_dir():
                raise LoadError(f"Папка «{label}» не найдена: {path}")
            if not self._looks_like_ini_dir(path):
                raise LoadError(
                    f"Папка «{label}» не похожа на папку INI мода (нет Object/MappedImages/INI-файлов): {path}"
                )
            if len(path.parents) < 2:
                raise LoadError(f"Некорректный путь «{label}»: {path}")

        log("Загрузка данных из мода-источника…")
        source = self._load_all(self.source_ini, normalize=False, warnings=warnings, log=log)
        log("Загрузка данных из целевого мода…")
        target = self._load_all(self.target_ini, normalize=True, warnings=warnings, log=log)

        log("Парсинг данных…")
        indexs: dict[str, list[list]] = {}
        parse_warnings: list[str] = []

        def put(key: str, result: tuple[list[list], list[str]]) -> None:
            blocks, warns = result
            indexs[key] = blocks
            parse_warnings.extend(warns)

        put("Object", _parse_multi(source["Object"], WORDS_OBJECT1, WORDS_OBJECT2))
        put("FX", _parse_multi(source["FX"], WORDS_FX, []))
        put("OCL", _parse_multi(source["OCL"], WORDS_OCL, []))
        put("Armor", _parse_single(source["Armor"], WORD_ARMOR, 1))
        put("CBTN", _parse_single(source["CBTN"], WORD_CBTN, 1))
        put("CSET", _parse_single(source["CSET"], WORD_CSET, 1))
        put("Locomotor", _parse_single(source["Locomotor"], WORD_LOCOMOTOR, 1))
        put("Particle", _parse_single(source["Particle"], WORD_PARTICLE, 1))
        put("Science", _parse_single(source["Science"], WORD_SCIENCE, 1))
        put("Audio", _parse_multi(source["Audio"], WORDS_AUDIO, []))
        put("Special", _parse_single(source["Special"], WORD_SPECIAL, 1))
        put("Upgrade", _parse_single(source["Upgrade"], WORD_UPGRADE, 1))
        put("Weapon", _parse_single(source["Weapon"], WORD_WEAPON, 1))
        put("Image", _parse_single(source["Image"], WORD_IMAGE, 1))

        self.source_texts = source
        self.target_texts = target
        self.source_indexs = indexs
        self._source_tokens = {
            key: {token for block in blocks for token in block[2].split()}
            for key, blocks in indexs.items()
        }

        all_warnings = warnings + parse_warnings
        for message in all_warnings:
            log(f"[ВНИМАНИЕ] {message}")

        self._loaded = True
        self.reset_session_state()

        total_blocks = sum(len(v) for v in indexs.values())
        log(f"Парсинг завершён: {total_blocks} блоков.")
        return LoadStats(
            warnings=all_warnings,
            index_counts={k: len(v) for k, v in indexs.items()},
        )

    @staticmethod
    def _looks_like_ini_dir(path: Path) -> bool:
        markers = (
            "Object",
            "MappedImages",
            "Weapon.ini",
            "CommandButton.ini",
            "Armor.ini",
            "FXList.ini",
        )
        return any((path / marker).exists() for marker in markers)

    @staticmethod
    def _read_lines(path: Path, normalize: bool) -> list[str]:
        with open(path, "r", encoding="utf-8", errors="replace") as fh:
            lines = fh.readlines()
        if normalize:
            return good_list_string(lines)
        if lines and not lines[-1].endswith(("\n", "\r")):
            lines[-1] = lines[-1] + "\n"
        return lines

    def _load_all(
        self, ini_dir: Path, *, normalize: bool, warnings: list[str], log: LogFn
    ) -> dict[str, list[str]]:
        texts: dict[str, list[str]] = {key: [] for key in DEPS_FOR}

        def add_file(key: str, path: Path, *, warn_missing: bool = True) -> None:
            if path.is_file():
                lines = self._read_lines(path, normalize)
                texts[key].extend(lines)
                if not normalize:
                    texts[key].append("\n")
            elif warn_missing:
                warnings.append(f"Файл не найден: {path}")

        def add_folder(key: str, folder: Path, *, recursive: bool = False, warn_missing: bool = False) -> None:
            if not folder.is_dir():
                if warn_missing:
                    warnings.append(f"Папка не найдена: {folder}")
                return
            pattern = "*.ini"
            files = folder.rglob(pattern) if recursive else folder.iterdir()
            for path in sorted(p for p in files if p.is_file()):
                add_file(key, path, warn_missing=False)

        # Object / Image: в main.py читались из .Editor/this_Object.ini и this_Image.ini,
        # которые собирались из этих папок. Читаем исходные папки напрямую и ничего
        # не пишем в мод на этапе загрузки.
        add_folder("Object", ini_dir / "Object", recursive=True, warn_missing=False)
        add_file("Armor", ini_dir / "Armor.ini")
        add_file("CBTN", ini_dir / "CommandButton.ini")
        add_file("CSET", ini_dir / "CommandSet.ini")
        add_file("FX", ini_dir / "FXList.ini")
        add_folder("FX", ini_dir / "FXList")
        add_file("Locomotor", ini_dir / "Locomotor.ini")
        add_file("OCL", ini_dir / "ObjectCreationList.ini")
        add_file("Particle", ini_dir / "ParticleSystem.ini")
        add_folder("Particle", ini_dir / "ParticleSystem")
        add_file("Science", ini_dir / "Science.ini")
        add_file("Audio", ini_dir / "SoundEffects.ini")
        add_folder("Audio", ini_dir / "SoundEffects")
        add_file("Audio", ini_dir / "Voice.ini")
        add_file("Special", ini_dir / "SpecialPower.ini")
        add_file("Upgrade", ini_dir / "Upgrade.ini")
        add_file("Weapon", ini_dir / "Weapon.ini")
        add_folder("Image", ini_dir / "MappedImages", recursive=True, warn_missing=False)

        return texts

    # --------------------------- перенос ---------------------------

    def transfer(
        self, object_id: str, type_key: str | None = None, log: LogFn | None = None
    ) -> TransferResult:
        log = log or _noop_log
        if not self._loaded:
            raise TransferError("Моды ещё не загружены.")

        object_id = (object_id or "").strip()
        if not object_id:
            raise TransferError("Не указан ID объекта.")
        type_key = (type_key or DEFAULT_TYPE).strip() or DEFAULT_TYPE
        if type_key not in VALID_TYPES:
            raise TransferError(f"Неизвестный тип «{type_key}».")

        if object_id not in self._source_tokens.get(type_key, set()):
            raise TransferError(
                f"Элемент «{object_id}» типа {type_key} не найден в моде-источнике."
            )

        result = TransferResult()
        if (type_key, object_id) in self.accepted:
            message = f"«{object_id}» ({type_key}) уже есть в накопителе — пропускаю."
            log(message)
            result.skipped.append((type_key, object_id))
            return result

        self.stage_dir.mkdir(parents=True, exist_ok=True)

        if type_key == "Object":
            cbtn_text = self._generate_cbtn(object_id, log)
            self._append_stage_text("CommandButton.ini", cbtn_text)

        self.pending.append((type_key, object_id))
        self.accepted.add((type_key, object_id))

        self._process_pending(log, result)
        self._remove_empty_stage_ini()
        return result

    def _source_has(self, type_key: str, object_id: str) -> bool:
        return object_id in self._source_tokens.get(type_key, set())

    def _process_pending(self, log: LogFn, result: TransferResult) -> None:
        while self.pending:
            key, dep = self.pending.popleft()
            if not dep or dep.lower() == "none":
                continue

            if self._already_in_target(key, dep):
                message = f"{dep} уже есть в WmD — пропускаю."
                log(message)
                result.skipped.append((key, dep))
                continue

            if key in ("Model", "Sound", "Mapped"):
                if self._copy_asset(key, dep, log):
                    result.added.append((key, dep))
                else:
                    message = f"{key} «{dep}» не найден в моде-источнике — пропускаю."
                    result.warnings.append(message)
                    log(f"[ВНИМАНИЕ] {message}")
                continue

            piece_text = self._find_piece(key, dep)
            if piece_text is None:
                message = f"{key} «{dep}» не найден в моде-источнике — пропускаю."
                result.warnings.append(message)
                log(f"[ВНИМАНИЕ] {message}")
                continue

            self._append_stage_piece(key, piece_text)
            result.added.append((key, dep))
            log(f"Добавлен {dep} в файл {REDUCT_TO_FULL[key]}.ini")

            for next_key, next_dep in self._extract_deps(key, dep, piece_text):
                if not next_dep or next_dep.lower() == "none":
                    continue
                if (next_key, next_dep) in self.accepted:
                    continue
                self.accepted.add((next_key, next_dep))
                self.pending.append((next_key, next_dep))

    def _already_in_target(self, key: str, dep: str) -> bool:
        target_lines = self.target_texts.get(key, [])
        if key == "Object" and f"ObjectReskin {dep}" in target_lines:
            return True
        stroka = f"{REDUCT_TO_FULL.get(key, '')} {dep}"
        return stroka in target_lines

    def _find_piece(self, key: str, dep: str) -> list[str] | None:
        for ind in self.source_indexs.get(key, []):
            if dep in ind[2].split():
                return self.source_texts[key][ind[0] - 1 : ind[1]]
        return None

    def _append_stage_text(self, filename: str, text: str) -> Path:
        self.stage_dir.mkdir(parents=True, exist_ok=True)
        path = self.stage_dir / filename
        with open(path, "a", encoding="utf-8") as fh:
            fh.write(text)
        return path

    def _append_stage_piece(self, key: str, piece_text: list[str]) -> Path:
        filename = REDUCT_TO_FULL[key] + ".ini"
        text = "".join(piece_text) + "\n"
        return self._append_stage_text(filename, text)

    def _remove_empty_stage_ini(self) -> None:
        if not self.stage_dir.is_dir():
            return
        for path in list(self.stage_dir.rglob("*.ini")):
            try:
                if path.is_file() and path.stat().st_size == 0:
                    path.unlink()
            except OSError:
                pass

    # ------------------- извлечение зависимостей -------------------

    def _sub_find_fx(self, object_id: str) -> tuple[int, list[list]]:
        res: list[list] = []
        found = False
        end = -1
        remember = -1
        for data in self.source_indexs.get("FX", []):
            if found:
                if data[0] >= end:
                    break
                res.append(data)
            if object_id in data[2].split():
                found = True
                end = data[1]
                remember = data[0]
        return remember, res

    def _extract_deps(self, type_key: str, object_id: str, piece_text: list[str]) -> list[tuple[str, str]]:
        deps = DEPS_FOR.get(type_key, {})
        gtext = good_list_string(piece_text)
        result: list[tuple[str, str]] = []

        def add(target_key: str, dep: str) -> None:
            result.append((target_key, dep))

        if type_key == "FX":
            remember, t_indexs = self._sub_find_fx(object_id)
            if not t_indexs:
                return result
            for key, val in deps.items():
                for dep_kw in val:
                    for line in t_indexs:
                        if dep_kw not in line[2]:
                            continue
                        buf = gtext[line[0] - remember : line[1] - remember]
                        for gstr in buf:
                            if "Name" in gstr and re.match(r"\bName\b\s*=", gstr):
                                ln = gstr.split()
                                if ln:
                                    add(key, ln[-1])
        elif type_key == "Object":
            for key, val in deps.items():
                for dep_kw in val:
                    last_ln: list[str] | None = None
                    for gstr in gtext:
                        if dep_kw in gstr and re.match(
                            r"\b" + re.escape(dep_kw) + r"\b" + r"\s*=", gstr
                        ):
                            ln = gstr.split()
                            last_ln = ln
                            if not ln:
                                continue
                            if "Rider" in dep_kw:
                                if key == "CSET" and len(ln) >= 2:
                                    add(key, ln[-2])
                                elif key == "Object" and len(ln) >= 3:
                                    add(key, ln[2])
                            elif "ModelNames" in dep_kw or "Sounds" in dep_kw or "Locomotor" in dep_kw:
                                for item in ln[3:]:
                                    add(key, item)
                            elif "BuildVariations" in dep_kw:
                                for item in ln[2:]:
                                    add(key, item)
                            elif "UpgradeOCL" in dep_kw or "RevealLevel" in dep_kw:
                                if key == "Science" and len(ln) >= 2:
                                    add(key, ln[-2])
                                elif key == "OCL" and ln:
                                    add(key, ln[-1])
                            else:
                                add(key, ln[-1])
                        elif (
                            dep_kw == "ObjectReskin"
                            and dep_kw in gstr
                            and re.match(r"\b" + re.escape(dep_kw) + r"\b" + r"\s*", gstr)
                        ):
                            if last_ln:
                                add(key, last_ln[-1])
        elif type_key == "CBTN":
            for key, val in deps.items():
                for dep_kw in val:
                    for gstr in gtext:
                        if dep_kw in gstr and re.match(
                            r"\b" + re.escape(dep_kw) + r"\b" + r"\s*=", gstr
                        ):
                            ln = gstr.split()
                            if not ln:
                                continue
                            if "ModelNames" in dep_kw or "Science" in dep_kw:
                                for item in ln[2:]:
                                    add(key, item)
                            else:
                                add(key, ln[-1])
        else:
            for key, val in deps.items():
                for dep_kw in val:
                    for gstr in gtext:
                        if dep_kw in gstr and re.match(
                            r"\b" + re.escape(dep_kw) + r"\b" + r"\s*=", gstr
                        ):
                            ln = gstr.split()
                            if not ln:
                                continue
                            if "Rider" in dep_kw:
                                if key == "CSET" and len(ln) >= 2:
                                    add(key, ln[-2])
                                elif key == "Object" and len(ln) >= 3:
                                    add(key, ln[2])
                            elif "ModelNames" in dep_kw or "Sounds" in dep_kw:
                                for item in ln[2:]:
                                    add(key, item)
                            elif "FXList" in dep_kw and ":" in gstr:
                                val_str = ln[-1]
                                val_str = val_str[val_str.rfind(":") + 1 :]
                                # Как в main.py: extend(строка) добавляет символы.
                                for item in val_str:
                                    add(key, item)
                            elif "ParticleSystem" in dep_kw and ":" in gstr:
                                val_str = ln[-1]
                                val_str = val_str[val_str.rfind(":") + 1 :]
                                for item in val_str:
                                    add(key, item)
                            elif "ScatterRadiusUpgrade" in dep_kw:
                                if len(ln) >= 2:
                                    add(key, ln[-2])
                            else:
                                add(key, ln[-1])

        return result

    # --------------------- генерация CommandButton ---------------------

    def _generate_cbtn(self, object_id: str, log: LogFn) -> str:
        text = [
            f"CommandButton Command_Construct{object_id}\n",
            "   Command       = UNIT_BUILD\n",
            f"   Object        = {object_id}\n",
            f"   TextLabel     = WMD:{object_id}\n",
            "   ButtonImage = None\n",
            "   ButtonBorderType        = BUILD\n",
            f"   DescriptLabel           = WMD:{object_id}if\n",
            "End\n",
        ]
        cbtn_lines = self.source_texts.get("CBTN", [])

        img = ""
        found_index = -1
        for i, val in enumerate(cbtn_lines):
            if object_id in val.split():
                found_index = i
                c = 1
                while i + c < len(cbtn_lines):
                    if "ButtonImage" in cbtn_lines[i + c]:
                        parts = cbtn_lines[i + c].split()
                        if parts:
                            img = parts[-1]
                        break
                    c += 1
                break

        if img:
            for i, val in enumerate(text):
                if "ButtonImage" in val:
                    text[i] = f"   ButtonImage   = {img}\n"
        else:
            log("Картинка для CommandButton-а пустая! Проверьте правильность работы.")

        command = ""
        if found_index >= 0:
            c = -1
            while found_index + c < len(cbtn_lines):
                idx = found_index + c
                if idx < 0:
                    c += 1
                    continue
                val = cbtn_lines[idx]
                if "Command" in val and "=" in val:
                    parts = val.split()
                    if parts:
                        command = parts[-1]
                    break
                c += 1

        if command:
            for i, val in enumerate(text):
                if "Command" in val and "=" in val:
                    text[i] = f"   Command   = {command}\n"
        else:
            log("Command для CommandButton-а пустой! Проверьте правильность работы.")

        return "".join(text)

    # -------------------------- ассеты --------------------------

    def _copy_to_stage(self, source_file: Path) -> None:
        self.stage_dir.mkdir(parents=True, exist_ok=True)
        dest = self.stage_dir / source_file.name
        with open(source_file, "rb") as rf:
            data = rf.read()
        with open(dest, "wb") as wf:
            wf.write(data)

    def _copy_asset(self, key: str, dep: str, log: LogFn) -> bool:
        source_root = self.source_mod_root
        source_data = self.source_ini.parent
        dep_lower = dep.lower()

        if key == "Model":
            w3d_dir = source_root / "Art" / "W3D"
            model_file: Path | None = None
            if w3d_dir.is_dir():
                for candidate in w3d_dir.rglob("*"):
                    if candidate.is_file() and candidate.suffix.lower() == ".w3d" and candidate.stem.lower() == dep_lower:
                        model_file = candidate
                        break
            if model_file is None:
                return False

            self._copy_to_stage(model_file)
            log(f"Файл модели {dep} был обработан!")

            parsed = parser_w3d(model_file, 1)
            texture_stems = [Path(name).stem.lower() for name in parsed]

            tex_dirs = [
                source_root / "Art" / "Textures",
                source_data / "English" / "Art" / "Textures",
            ]
            for tex_dir in tex_dirs:
                if not tex_dir.is_dir():
                    continue
                for tex_file in tex_dir.rglob("*"):
                    if not tex_file.is_file():
                        continue
                    if tex_file.stem.lower() in texture_stems:
                        self._copy_to_stage(tex_file)
            return True

        if key == "Sound":
            audio_dir = source_data / "Audio"
            if audio_dir.is_dir():
                for candidate in audio_dir.rglob("*"):
                    if (
                        candidate.is_file()
                        and candidate.suffix.lower() == ".wav"
                        and candidate.stem.lower() == dep_lower
                    ):
                        self._copy_to_stage(candidate)
                        log(f"Файл звука {dep} был обработан!")
                        return True
            return False

        if key == "Mapped":
            tex_dirs = [
                source_root / "Art" / "Textures",
                source_data / "English" / "Art" / "Textures",
            ]
            for tex_dir in tex_dirs:
                if not tex_dir.is_dir():
                    continue
                for tex_file in tex_dir.rglob("*"):
                    if tex_file.is_file() and tex_file.name.lower() == dep_lower:
                        self._copy_to_stage(tex_file)
                        log(f"Файл картинки {dep} был обработан!")
                        return True
            return False

        return False

    # -------------------------- применение --------------------------

    def _build_apply_plan(
        self,
    ) -> tuple[list[tuple[Path, Path, str]], list[tuple[Path, Path]]]:
        ini_plan: list[tuple[Path, Path, str]] = []
        asset_plan: list[tuple[Path, Path]] = []

        def add_ini(stage_name: str, target_file: Path, key: str) -> None:
            stage_file = self.stage_dir / stage_name
            if stage_file.is_file() and stage_file.stat().st_size > 0:
                ini_plan.append((stage_file, target_file, key))

        add_ini("Object.ini", self.target_ini / "Object" / "editor_Object.ini", "Object")
        add_ini(
            "MappedImage.ini",
            self.target_ini / "MappedImages" / "TextureSize_512" / "editor_Icon.ini",
            "Image",
        )
        for key in [
            "FX",
            "OCL",
            "Armor",
            "CBTN",
            "CSET",
            "Locomotor",
            "Particle",
            "Science",
            "Audio",
            "Special",
            "Upgrade",
            "Weapon",
        ]:
            full = REDUCT_TO_FULL[key]
            target_name = "SoundEffects" if key == "Audio" else full
            add_ini(f"{full}.ini", self.target_ini / f"{target_name}.ini", key)

        target_root = self.target_mod_root
        target_data = self.target_ini.parent
        for stage_file in sorted(self.stage_dir.rglob("*")):
            if not stage_file.is_file():
                continue
            suffix = stage_file.suffix.lower()
            if suffix == ".w3d":
                dest = target_root / "Art" / "W3D" / stage_file.name
            elif suffix in (".tga", ".dds"):
                dest = target_root / "Art" / "Textures" / stage_file.name
            elif suffix == ".wav":
                dest = target_data / "Audio" / "Sounds" / stage_file.name
            else:
                continue
            asset_plan.append((stage_file, dest))

        return ini_plan, asset_plan

    def apply_files(self, log: LogFn | None = None) -> ApplyResult:
        log = log or _noop_log
        if not self._loaded:
            raise ApplyError("Моды ещё не загружены.")

        if not self.has_staged_data():
            raise NothingToApply(
                "Нет подготовленных файлов для применения. Сначала нажмите «Перенести»."
            )

        ini_plan, asset_plan = self._build_apply_plan()
        if not ini_plan and not asset_plan:
            raise NothingToApply(
                "В накопителе нет файлов, которые можно применить. Сначала нажмите «Перенести»."
            )

        affected = [target_file for _, target_file, _ in ini_plan]
        affected += [dest for _, dest in asset_plan]

        try:
            archive = backups_mod.create_backup(
                backups_dir=self.backups_dir,
                files=affected,
                mod_root=self.target_mod_root,
                source_ini=self.source_ini,
                target_ini=self.target_ini,
            )
        except Exception as exc:  # noqa: BLE001 - любая ошибка бэкапа должна отменить применение
            raise BackupError(
                f"Не удалось создать бэкап ({exc}). Применение отменено, целевой мод не изменён."
            ) from exc

        log(f"Бэкап создан: {archive}")

        errors: list[str] = []
        applied_ini: list[Path] = []
        applied_assets: list[Path] = []

        for stage_file, target_file, key in ini_plan:
            try:
                text = stage_file.read_text(encoding="utf-8", errors="replace")
                with open(target_file, "a", encoding="utf-8") as fh:
                    fh.write("\n" + text + "\n")
                self.target_texts[key].extend(good_list_string(text.splitlines(keepends=True)))
                applied_ini.append(target_file)
                log(f"Применён файл: {target_file}")
            except OSError as exc:
                errors.append(f"{target_file}: {exc}")
                log(f"[ОШИБКА] Не удалось применить {stage_file.name} → {target_file}: {exc}")

        for stage_file, dest in asset_plan:
            try:
                dest.parent.mkdir(parents=True, exist_ok=True)
                shutil.copyfile(stage_file, dest)
                applied_assets.append(dest)
                log(f"Скопирован файл: {dest}")
            except OSError as exc:
                errors.append(f"{dest}: {exc}")
                log(f"[ОШИБКА] Не удалось скопировать {stage_file.name} → {dest}: {exc}")

        if errors:
            raise ApplyError(
                "Применение завершено с ошибками. Подробности в логе; "
                f"бэкап для восстановления: {archive}. Очередь не очищена."
            )

        clear_staging(self.stage_dir)
        self.reset_session_state()
        log("Очередь и папка .Editor очищены.")
        return ApplyResult(archive=archive, ini_files=applied_ini, asset_files=applied_assets)
