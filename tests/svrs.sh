# svrs.sh: after a build: states, take the cartridge (c1x), save in slot 1 (F5), then from r1b (c1x made quiet: quiet.sh)
# restore slot 1 (F7): rs2.png and the state compared with c1x
cd /d/Projects/Retro/TVC/agi/TVCAGI
S=/d/Projects/Retro/TVC/agi/TVCAGI/tests
bash $S/states.sh
bash $S/cart.sh > /dev/null
bash $S/say.sh $S/c1.tvcstate c1x ' ' 100 > /dev/null
bash $S/quiet.sh $S/c1x.tvcstate                 # (no popup up: F5 and the rest are read)
bash $S/key.sh $S/c1x.tvcstate sv1 0 63 60
bash $S/say.sh $S/sv1.tvcstate sv2 '1' 150
ls -la AGISAVE1.CAS
bash $S/rs.sh 1
