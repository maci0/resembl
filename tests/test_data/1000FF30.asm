; ---- 1000FF30 ----
?_1831:
    mov eax, dword [esp+8H]
    xor ecx, ecx
    cmp eax, ecx
    jz ?_1832
    mov byte [eax], 2
    mov byte [eax+1H], cl
    mov dword [eax+6H], ecx
?_1832: mov eax, dword [esp+4H]
    mov ecx, dword [eax+10H]
    push ecx
    call ?_2817
    add esp, 4
    neg eax
    sbb eax, eax
    inc eax
    ret
    nop
    nop
    nop
    nop
    nop
    nop
    nop
