; ---- 1000EBC4 ----
?_1655:
    mov eax, dword [esp+10H]
    test eax, eax
    jnz ?_1656
    mov eax, dword [esp+4H]
    test eax, eax
    jnz ?_1656
    mov eax, dword [esp+8H]
?_1656: mov edx, dword [esi+14H]
    fld dword [esi+18H]
    fadd dword [eax+edx]
    add eax, edx
    fstp dword [eax]
    mov eax, dword [esp+14H]
    test eax, eax
    jz ?_1657
    mov byte [eax], 1
?_1657: xor eax, eax
    pop esi
    add esp, 8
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
