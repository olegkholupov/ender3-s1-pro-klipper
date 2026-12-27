; Author: Oleg Kholupov
; Copyright: Oleg Kholupov
; Trademark: Oleg Kholupov
; Cold fixture only. Empty bed, supervised run, no active mesh.
G28
G90
G1 Z20 F240
G1 X110 Y115 F1800
M400
; Emulate only the job binding normally issued after hot prime.
SET_GCODE_VARIABLE MACRO=END_PRINT VARIABLE=job VALUE="'/home/klipper/printer_data/gcodes/Park9Cold20.gcode'"
END_PRINT HEIGHT=20
