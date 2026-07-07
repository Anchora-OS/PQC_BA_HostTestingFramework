#!/bin/bash

gnome-terminal -- bash -i -c "
cd ~/zephyrproject/PQC_BA_HostTestingFramework
echo 'Python ready for testing. Happy Coding :)'

python3 ./code/main.py
exec bash
"
