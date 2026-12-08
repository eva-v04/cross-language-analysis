#!/bin/bash

echo "npm package name"
package_name=$1
package_version=$2
echo "Downloading $package_name"

if [ -z "$package_name" ]; then
    echo "No package name provided"
    exit 1
fi

if [ -z "$package_version" ]; then
    echo "No package version provided, using latest"
    package_version="latest"
fi

folder_name="$(pwd)/static/gasket_analysis_${package_name}_${package_version}"
mkdir -p "$folder_name"
chmod 777 "$folder_name"

docker run --rm --cap-add=SYS_PTRACE --user root \
    -v "$folder_name:/results" \
    grgalex/gasket:0.1.0 \
    /bin/bash -c "
        set -e
        npm init -y
        npm install --unsafe-perm node-addon-api node-gyp $package_name@$package_version
        rm -rf ./node_modules/$package_name/test ./node_modules/$package_name/install
        TARGET_ROOT=\"./node_modules/$package_name\"
        if ! find \"\$TARGET_ROOT\" -name '*.node' -print -quit | grep -q .; then
            ALT_NODE=\$(find ./node_modules -name '*.node' ! -path './node_modules/node-gyp/*' ! -path './node_modules/node-addon-api/*' | head -n 1)
            if [ -n \"\$ALT_NODE\" ]; then
                TARGET_ROOT=\$(dirname \"\$ALT_NODE\")
            fi
        fi
        echo \"Running gasket with root: \$TARGET_ROOT\"
        gasket --root=\"\$TARGET_ROOT\" -o=/results/bridges_$package_name.json
    "