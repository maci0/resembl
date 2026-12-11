; ---- 10003140 ----
?_0229:
    mov eax, dword [esp+4H]
    mov ecx, dword [esp+8H]
    cmp ecx, dword [eax+4H]
    jnc ?_0231
    add eax, 16
    test ecx, ecx
    jbe ?_0232
?_0230: mov edx, dword [eax]
    dec ecx
    lea eax, [eax+edx+4H]
    jnz ?_0230
    ret
?_0231: xor eax, eax
?_0232: ret
    nop
    nop
    nop
    nop
    nop
    nop
    nop
    nop
    nop
    nop
    nop
    nop
    nop
    nop
    nop
