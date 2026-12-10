#!/bin/bash

package_name=$1
package_version=$2

if [ -z "$package_name" ]; then
    echo "Error. Please provide a package name"
    exit 1
fi

if [ -z "$package_version" ]; then
    package_version="latest"
fi

SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
PROJECT_ROOT="$(dirname "$SCRIPT_DIR")"

# ACTIVATE VIRTUAL ENVIRONMENT
source "$SCRIPT_DIR/djangoenv/bin/activate"

WEB_STATIC="$SCRIPT_DIR/static"
OUTPUT_DIR="$WEB_STATIC/cross_analysis_${package_name}_${package_version}"
mkdir -p "$OUTPUT_DIR"

#gasket analysis bridges file
GASKET_BRIDGES="$WEB_STATIC/gasket_analysis_${package_name}_${package_version}/bridges_${package_name}.json"

# GHIDRA Mangled JSON file
GHIDRA_MANGLED_JSON="$WEB_STATIC/ghidra_${package_name}.json"

# Output files
OUTPUT_JSON="$OUTPUT_DIR/${package_name}.json"
OUTPUT_HTML="$OUTPUT_DIR/${package_name}.html"

# Determine the target directory for analysis
SPECIFIC_NM="$WEB_STATIC/analysis_${package_name}_${package_version}/node_modules/${package_name}"
GLOBAL_NM="$HOME/node_modules/${package_name}"

if [ -d "$SPECIFIC_NM" ]; then
    TARGET_DIR="$SPECIFIC_NM"
elif [ -d "$GLOBAL_NM" ]; then
    TARGET_DIR="$GLOBAL_NM"
else
    TARGET_DIR="$WEB_STATIC/gasket_analysis_${package_name}_${package_version}/node_modules/${package_name}"
fi

echo "Target directory for Jelly analysis: $TARGET_DIR"

# Change to the directory where the Jelly tool is located
cd "$PROJECT_ROOT/jelly"

EXTRA_ARGS=""

# Check if the GASKET_BRIDGES file exists and is not empty
if [ ! -f "$GASKET_BRIDGES" ] || [ ! -s "$GASKET_BRIDGES" ]; then
    echo "NO BRIDGES FOUND: Could not find bridges file ($GASKET_BRIDGES). Cannot perform Cross-Language analysis."
    exit 1
fi

EXTRA_ARGS="--bridges $GASKET_BRIDGES"

if [ -f "$GHIDRA_MANGLED_JSON" ] && [ -s "$GHIDRA_MANGLED_JSON" ]; then
    EXTRA_ARGS="$EXTRA_ARGS --ghidra $GHIDRA_MANGLED_JSON"
fi

echo "Running Jelly with args: $EXTRA_ARGS"

node lib/main.js --api-usage --external-matches \
  $EXTRA_ARGS \
  -j "$OUTPUT_JSON" \
  -m "$OUTPUT_HTML" \
  "$TARGET_DIR"

echo "Cross-Language analysis completed! Results saved to: $OUTPUT_DIR"