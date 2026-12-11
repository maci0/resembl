; ---- 10010140 ----
?_1852:
    mov eax, dword [?_5380]
    push ebx
    push esi
    mov esi, dword [esp+0CH]
    push edi
    mov ecx, dword [esi+26H]
    mov dword [esi+10H], eax
    push ecx
    call ?_2706
    mov ebx, eax
    add esp, 4
    test ebx, ebx
    jnz ?_1853
    pop edi
    pop esi
    mov eax, 1
    pop ebx
    ret
