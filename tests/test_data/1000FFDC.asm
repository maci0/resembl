; ---- 1000FFDC ----
?_1839:
    mov ecx, dword [esi+14H]
    mov edx, dword [eax+194H]
    add ecx, edx
    mov edx, 0
    sets dl
    dec edx
    and ecx, edx
    cmp ecx, 50
    jl ?_1840
    mov ecx, 50
?_1840: mov dword [eax+194H], ecx
    xor eax, eax
    pop esi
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
