"""
Command line tool to validate Office document XML files against XSD schemas and tracked changes.

Usage:
    python validate.py <path> [--original <original_file>] [--auto-repair] [--author NAME]

The first argument can be either:
- An unpacked directory containing the Office document XML files
- A packed Office file (.docx/.pptx) which will be unpacked to a temp directory

Exit status: 0 passed, 1 failed, 2 usage error, 3 incomplete.

Auto-repair fixes:
- paraId/durableId values that exceed OOXML limits
- Missing xml:space="preserve" on w:t elements with whitespace
"""

import argparse
import atexit
import os
import shutil
import sys
import tempfile
import zipfile
from pathlib import Path
from xml.etree.ElementTree import ParseError

# 复用客户端预装的共享 Python 依赖（defusedxml 等）：office → scripts → docx → skills → <ROOT>
_deps = os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "..", "..", "runtime-deps", "python-libs")
if os.path.isdir(_deps):
    sys.path.insert(0, _deps)

INCOMPLETE = 3  # 2 留给 argparse 的参数错误。


def check_parts(directory, extension):
    """在加载 XSD 校验器前核实包结构。损坏的输入始终失败。"""
    main = {".docx": "word/document.xml", ".pptx": "ppt/presentation.xml"}[extension]
    for name in ("[Content_Types].xml", "_rels/.rels", main):
        if not (directory / name).is_file():
            raise ValueError(f"Missing Office part: {name}")


def check_xml(directory):
    from defusedxml import ElementTree
    for pattern in ("*.xml", "*.rels"):
        for part in directory.rglob(pattern):
            ElementTree.parse(part)


def check_original(path, extension):
    if not path.is_file() or path.suffix.lower() != extension:
        raise ValueError(f"Invalid original document: {path}")
    with tempfile.TemporaryDirectory() as directory, zipfile.ZipFile(path) as archive:
        archive.extractall(directory)
        check_parts(Path(directory), extension)
        check_xml(Path(directory))


def main():
    parser = argparse.ArgumentParser(description="Validate Office document XML files")
    parser.add_argument(
        "path",
        help="Path to unpacked directory or packed Office file (.docx/.pptx)",
    )
    parser.add_argument(
        "--original",
        required=False,
        default=None,
        help="Path to original file (.docx/.pptx). If omitted, all XSD errors are reported and redlining validation is skipped.",
    )
    parser.add_argument(
        "-v",
        "--verbose",
        action="store_true",
        help="Enable verbose output",
    )
    parser.add_argument(
        "--auto-repair",
        action="store_true",
        help="Automatically repair common issues (hex IDs, whitespace preservation)",
    )
    parser.add_argument(
        "--author",
        default="Claude",
        help="Author name for redlining validation (default: Claude)",
    )
    args = parser.parse_args()

    path = Path(args.path)
    if not path.exists():
        raise ValueError(f"{path} does not exist")

    original_file = Path(args.original) if args.original else None

    file_extension = (original_file or path).suffix.lower()
    if file_extension not in (".docx", ".pptx"):
        raise ValueError(f"Expected .docx or .pptx for {path}. Use --original for directories.")

    if path.is_file() and path.suffix.lower() == file_extension:
        temp_dir = tempfile.mkdtemp()
        # 解包目录在进程退出时清理（含 sys.exit），避免每次校验泄漏 /tmp 目录
        atexit.register(shutil.rmtree, temp_dir, ignore_errors=True)
        with zipfile.ZipFile(path, "r") as zf:
            zf.extractall(temp_dir)
        unpacked_dir = Path(temp_dir)
    elif path.is_dir():
        unpacked_dir = path
    else:
        raise ValueError(f"{path} is not a matching Office file or directory")

    check_parts(unpacked_dir, file_extension)
    try:
        if original_file:
            check_original(original_file, file_extension)
        from validators import DOCXSchemaValidator, PPTXSchemaValidator, RedliningValidator
    except ImportError as error:
        if (error.name or "").split(".")[0] not in {"lxml", "defusedxml"}:
            raise
        if (error.name or "").split(".")[0] == "lxml":
            check_xml(unpacked_dir)
        print(f"INCOMPLETE: 未完整验证，无法加载 {error.name}，未执行 XSD 校验。", file=sys.stderr)
        return INCOMPLETE

    match file_extension:
        case ".docx":
            validators = [
                DOCXSchemaValidator(unpacked_dir, original_file, verbose=args.verbose),
            ]
            if original_file:
                validators.append(
                    RedliningValidator(unpacked_dir, original_file, verbose=args.verbose, author=args.author)  
                )
        case ".pptx":
            validators = [
                PPTXSchemaValidator(unpacked_dir, original_file, verbose=args.verbose),
            ]

    if args.auto_repair:
        total_repairs = sum(v.repair() for v in validators)
        if total_repairs:
            print(f"Auto-repaired {total_repairs} issue(s)")

    success = all(v.validate() for v in validators)

    if not success:
        return 1
    if validators[0].skipped_xsd:
        print(f"INCOMPLETE: {validators[0].skipped_xsd} 个部件没有对应的 XSD。", file=sys.stderr)
        return INCOMPLETE
    print("All validations PASSED!")
    return 0


if __name__ == "__main__":
    try:
        raise SystemExit(main())
    except (ValueError, OSError, ParseError, zipfile.BadZipFile) as error:
        print(f"Error: {error}", file=sys.stderr)
        raise SystemExit(1)
