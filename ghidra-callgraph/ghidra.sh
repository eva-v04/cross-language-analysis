#!/bin/bash

if [ -z "$1" ]; then
	echo "Σφάλμα: Πρέπει να δώσεις τη διαδρομή ενός αρχείου."
        echo "Χρήση: $0 /διαδρομή/για/το/αρχείο.node"
        exit 1
fi

INPUT_FILE="$1"

if [ -n "$2" ]; then
	PACKAGE_NAME="$2"
else
	PACKAGE_NAME=$(basename "$INPUT_FILE" | cut -f 1 -d '.')
fi


export GHIDRA_INSTALL_DIR="/home/eva/Ptuxiakh/ghidra_11.2.1_PUBLIC"

OUTPUT_DIR="/home/eva/Ptuxiakh/web/static"
OUTPUT_FILE="$OUTPUT_DIR/ghidra_${PACKAGE_NAME}.json"

source /home/eva/venv/bin/activate

python3 -m ghidra_callgraph -i "$INPUT_FILE" -o "$OUTPUT_FILE" -n "$PACKAGE_NAME"

echo "Η ανάλυση ολοκληρώθηκε με επιτυχία!"
