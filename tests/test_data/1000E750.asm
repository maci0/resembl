; ---- 1000E750 ----
?_1609:
    mov eax, dword [?_5380]
    push esi
    mov esi, dword [esp+8H]
    mov ecx, dword [esi+10H]
    mov dword [esi+35H], eax
    push ecx
    push esi
    call ?_1389
    xor edx, edx
    push 1
    mov dx, word [esi+14H]
    mov dword [esi+10H], eax
    push edx
    push eax
    call ?_2524
    add esp, 20
    test eax, eax
    jnz ?_1610
    mov eax, 1
    pop esi
    ret
