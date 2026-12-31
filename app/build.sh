set -eu
cd "$(dirname "$0")"
mkdir -p dist
version=$(date +%s)
node_modules/.bin/esbuild src/main.jsx --alias:@=./src --jsx=automatic --bundle --minify --outfile=dist/main.js
sed "s@/src/main.jsx@/main.js?v=${version}@;s@</head>@<link rel=\"stylesheet\" href=\"/main.css?v=${version}\"></head>@" index.html >dist/index.html
