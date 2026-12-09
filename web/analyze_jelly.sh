#!/bin/bash
#import nmp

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

BASE_STATIC="$(pwd)/static"
folder_name="$BASE_STATIC/analysis_${package_name}_${package_version}" 
mkdir -p "$folder_name" 
cd "$folder_name" 

rm -f "$package_name.json" "$package_name.html"

npm install --prefix .  $package_name@$package_version

jelly -j "${package_name}.json" -m "${package_name}.html" ./node_modules/${package_name}	
