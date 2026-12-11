; ---- 10020401 ----
?_4223:
    mov eax, dword [esp+4H]
    mov ecx, eax
    and eax, 1FH
    sar ecx, 5
    lea eax, [eax+eax*8]
    mov ecx, dword [?_5809+ecx*4]
    lea eax, [ecx+eax*4+0CH]
    push eax
    call near [imp_LeaveCriticalSection]
    ret
