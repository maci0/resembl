; ---- 1000FBF0 ----
?_1797:
    mov eax, dword [esp+8H]
    test eax, eax
    jz ?_1798
    mov byte [eax], 1
    mov byte [eax+1H], 8
    mov dword [eax+6H], 0
?_1798: xor eax, eax
    ret
    nop
    nop
    nop
    nop
    nop
    nop
    nop
