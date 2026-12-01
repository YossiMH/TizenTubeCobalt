#!/data/data/com.termux/files/usr/bin/sh
# Idempotent liveness entry point for TermuxBoot and the Android guard keeper.
# This never clears an intentional supervisor stop or starts a TV session.
exec /data/data/com.termux/files/home/onn-policy-20261110/venv/bin/python \
  /data/data/com.termux/files/home/onn-policy-20261110/controller/supervision/supervise.py \
  --config /data/data/com.termux/files/home/onn-policy-20261110/controller/supervision/service.json ensure
