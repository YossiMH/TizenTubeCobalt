from pathlib import Path
import hashlib, os, shutil, subprocess, zipfile

root = Path(r".")
out = root / "out" / "onn" / "build-cast-v5"
if out.exists():
    shutil.rmtree(out)
(out / "classes").mkdir(parents=True)
(out / "dex").mkdir(parents=True)

sdk = Path(os.environ["ANDROID_SDK_ROOT"])
bt = sdk / "build-tools" / "36.0.0"
android_jar = sdk / "platforms" / "android-35" / "android.jar"
aapt2 = bt / "aapt2.exe"
d8 = bt / "d8.bat"
zipalign = bt / "zipalign.exe"
apksigner = bt / "apksigner.bat"
manifest = root / "tools" / "onn_key_guard" / "AndroidManifest.xml"
res = root / "tools" / "onn_key_guard" / "res"
src = root / "tools" / "onn_key_guard" / "src" / "dev" / "yossi" / "onnkeyguard"

def run(args):
    print("+", " ".join(map(str, args)))
    subprocess.run([str(x) for x in args], check=True)

run([aapt2, "compile", "--dir", res, "-o", out / "res.zip"])
run([aapt2, "link", "-I", android_jar, "--manifest", manifest,
     "--min-sdk-version", "26", "--target-sdk-version", "35",
     "-o", out / "onn-keyguard-v5-unsigned.apk", out / "res.zip"])
run(["javac", "-source", "8", "-target", "8", "-cp", android_jar,
     "-d", out / "classes", *sorted(src.glob("*.java"))])
classes = sorted((out / "classes" / "dev" / "yossi" / "onnkeyguard").glob("*.class"))
run([d8, "--lib", android_jar, "--min-api", "26", "--output", out / "dex", *classes])
shutil.copy2(out / "dex" / "classes.dex", out / "classes.dex")
with zipfile.ZipFile(out / "onn-keyguard-v5-unsigned.apk", "a", compression=zipfile.ZIP_DEFLATED) as zf:
    zf.write(out / "classes.dex", "classes.dex")
run([zipalign, "-f", "4", out / "onn-keyguard-v5-unsigned.apk", out / "onn-keyguard-v5-aligned.apk"])
run([apksigner, "sign", "--ks", Path(os.environ["TIZENTUBE_SIGNING_KEYSTORE"]),
     "--ks-key-alias", os.environ["TIZENTUBE_SIGNING_ALIAS"], "--ks-pass", "env:TIZENTUBE_SIGNING_STOREPASS", "--key-pass", "env:TIZENTUBE_SIGNING_KEYPASS",
     "--out", out / "onn-keyguard-v5.apk", out / "onn-keyguard-v5-aligned.apk"])
run([apksigner, "verify", "--verbose", "--print-certs", out / "onn-keyguard-v5.apk"])
apk = out / "onn-keyguard-v5.apk"
print("SHA256", hashlib.sha256(apk.read_bytes()).hexdigest())
print("APK", apk)
