; ---- 1000F030 ----
?_1704:
    push esi
    mov esi, dword [esp+8H]
    mov eax, dword [esi+10H]
    push eax
    call ?_2817
    add esp, 4
    test eax, eax
    jz ?_1705
    mov ecx, dword [esi+14H]
    xor edx, edx
    mov dx, word [eax]
    push ecx
    push edx
    call ?_2757
    add esp, 8
    xor eax, eax
    pop esi
    ret
