; ---- 1000FF84 ----
?_1835:
    push esi
    push edi
    lea esi, [ebx+14H]
    mov edi, 16
?_1836: mov eax, dword [esi]
    push eax
    call ?_2817
    add esp, 4
    test eax, eax
    jz ?_1837
    mov ecx, dword [ebx+10H]
    mov dword [eax+20CH], ecx
?_1837: add esi, 4
    dec edi
    jnz ?_1836
    pop edi
    pop esi
    xor eax, eax
    pop ebx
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
    nop
    nop
    nop
    nop
