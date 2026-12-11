; ---- 10020432 ----
?_4225:
    mov ecx, eax
    and eax, 1FH
    sar ecx, 5
    lea eax, [eax+eax*8]
    mov ecx, dword [?_5809+ecx*4]
    mov al, byte [ecx+eax*4+4H]
    and eax, 40H
    ret
