; ---- 10020360 ----
?_4218:
    mov eax, dword [esp+4H]
    cmp eax, dword [?_5811]
    jnc ?_4219
    mov ecx, eax
    and eax, 1FH
    sar ecx, 5
    lea eax, [eax+eax*8]
    mov ecx, dword [?_5809+ecx*4]
    test byte [ecx+eax*4+4H], 01H
    lea eax, [ecx+eax*4]
    jz ?_4219
    mov eax, dword [eax]
    ret
