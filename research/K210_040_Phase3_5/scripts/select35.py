from motion35 import *
z=json.loads((R/'configs/matched.json').read_text())
cfg=dict(status='simulation only, revise hip brackets before physical testing',name='B_quarter',policy='pathB_5000k',hip_pitch='2 x XC430-W240-T',knee='2 x XM430-W210-T',ankle_pitch='2 x XC430-W240-T',controller_Hz=50,servo_Hz=500,command_already_scaled=True,measurement='10 Hz lateral CoM, delay 1 packet, sigma 0.010 m',start_ramp_s=.9,stop_ramp_s=1.35,restart_phase_rad=[0,-np.pi],nominal_V=11.024,actuation_delay_ms=2,parameters=z['B_quarter'])
assert all(abs(v-.75*z['B_P3'][k]-.25*z['B_form'][k])<1e-12 for k,v in cfg['parameters'].items())
(R/'configs/recommended.json').write_text(json.dumps(cfg,indent=2))

