; ---- 1000D276 ----
?_1457:
    xor edi, edi
    lea esi, [ebx+14H]
?_1458: mov eax, dword [esi]
    push eax
    call ?_2817
    add esp, 4
    test eax, eax
    jz ?_1460
    mov cl, byte [eax+2H]
    cmp cl, 6
    jz ?_1459
    cmp cl, 7
    jnz ?_1460
?_1459: mov eax, dword [eax+20CH]
    cmp eax, -1
    jz ?_1460
    cmp eax, dword [ebx+10H]
    jnz ?_1461
?_1460: inc edi
    add esi, 4
    cmp edi, 16
    jl ?_1458
    pop edi
    pop esi
    xor eax, eax
    pop ebx
    ret
