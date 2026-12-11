; ---- 1001002C ----
?_1842:
    xor ecx, ecx
    mov cl, byte [eax+1B1H]
    mov edx, ecx
    mov ecx, dword [esi+14H]
    add ecx, edx
    mov edx, 0
    sets dl
    dec edx
    and ecx, edx
    cmp ecx, 255
    jl ?_1843
    mov ecx, 255
?_1843: test cl, cl
    mov byte [eax+1B1H], cl
    jbe ?_1844
    and ecx, 0FFH
    jmp ?_1845
?_1844: xor ecx, ecx
?_1845: mov byte [eax+1B1H], cl
    mov ecx, dword [esi+18H]
    push ecx
    push eax
    call ?_1244
    add esp, 8
    xor eax, eax
    pop esi
    ret
    nop
    nop
