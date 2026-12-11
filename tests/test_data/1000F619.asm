; ---- 1000F619 ----
?_1747:
    mov cl, byte [esi+5CH]
    inc dl
    mov byte [esi], dl
    mov eax, 100
    movsx edx, cl
    sub eax, edx
    push esi
    cdq
    sub eax, edx
    sar eax, 1
    add al, cl
    mov byte [esi+5CH], al
    call ?_2649
    push esi
    call ?_2642
    mov al, byte [edi]
    add esp, 8
    cmp al, 29
    jnz ?_1748
    push esi
    call ?_1955
    add esp, 4
?_1748: xor eax, eax
    mov al, byte [?_5532]
    push eax
    call ?_2440
    mov eax, dword [esp+14H]
    add esp, 4
    test eax, eax
    jz ?_1749
    mov byte [eax], 2
    mov byte [eax+1H], 0
    mov dword [eax+6H], 0
?_1749: pop edi
    xor eax, eax
    pop esi
    ret
    nop
    nop
    nop
