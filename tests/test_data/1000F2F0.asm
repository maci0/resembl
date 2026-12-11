; ---- 1000F2F0 ----
?_1727:
    mov eax, dword [?_5380]
    push esi
    push edi
    mov edi, dword [esp+0CH]
    mov ecx, dword [edi+14H]
    mov dword [edi+10H], eax
    push ecx
    push edi
    call ?_1389
    push 1
    push 437
    push eax
    mov dword [edi+14H], eax
    call ?_2524
    mov esi, eax
    add esp, 20
    test esi, esi
    jnz ?_1728
    pop edi
    mov eax, 1
    pop esi
    ret
