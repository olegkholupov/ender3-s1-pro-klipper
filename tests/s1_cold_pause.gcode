; Author: Oleg Kholupov
; Copyright: Oleg Kholupov
; Trademark: Oleg Kholupov
; Cold test only. Home separately. Expect RESUME rejection, then CANCEL_PRINT.
G90
G1 Z20 F240
G1 X110 Y110 F1800
M400
PAUSE
RESPOND TYPE=error MSG="Unexpected cold resume"
