#!/usr/bin/env bash
# Gets the kernel's own compiler (dtc) and patch checker (checkpatch.pl) and builds dtc in build/kernel.
# Needs git, gcc, flex and bison. On Windows: Git Bash with MSYS2's ucrt64 gcc and its flex and bison on the PATH.
set -euo pipefail
export MSYS_NO_PATHCONV=1
commit=a79543c10b2022bbe6bc557a4c2f945f3b959e9e  # the same Linux that the board files come from
mkdir -p "$(dirname "$0")/../build/kernel" && cd "$(dirname "$0")/../build/kernel"
[ -d .git ] || git init -q .
git config core.autocrlf false && git config core.symlinks false
git sparse-checkout set --no-cone /scripts/dtc/ /scripts/checkpatch.pl /scripts/spelling.txt \
  /scripts/const_structs.checkpatch /include/dt-bindings/ /include/uapi/linux/input-event-codes.h
git fetch -q --depth 1 --filter=blob:none https://github.com/torvalds/linux.git "$commit"
git checkout -q -f FETCH_HEAD
cp --remove-destination include/uapi/linux/input-event-codes.h include/dt-bindings/input/linux-event-codes.h
cd scripts/dtc
bison -d dtc-parser.y -o dtc-parser.tab.c
flex -o dtc-lexer.lex.c dtc-lexer.l
gcc -O1 -DNO_YAML -I libfdt -I . -o dtc dtc.c flattree.c fstree.c data.c livetree.c treesource.c srcpos.c checks.c \
  util.c dtc-lexer.lex.c dtc-parser.tab.c
./dtc --version
