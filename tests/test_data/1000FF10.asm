; ---- 1000FF10 ----
?_1829:
    mov eax, dword [esp+8H]
    xor ecx, ecx
    cmp eax, ecx
    jz ?_1830
    mov byte [eax+1H], cl
    mov dword [eax+6H], ecx
    mov byte [eax], 1
?_1830: xor eax, eax
    ret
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
