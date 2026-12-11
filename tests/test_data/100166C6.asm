; ---- 100166C6 ----
?_2516:
    mov ecx, dword [esi+14H]
    lea eax, [esi+14H]
    test ecx, ecx
    jz ?_2517
    push eax
    call ?_2520
    add esp, 4
?_2517: push esi
    call ?_2511
    add esp, 4
    test edi, edi
    jnz ?_2518
    mov eax, dword [esi+3FH]
    mov dword [ebp], eax
    jmp ?_2519
?_2518: mov ecx, dword [esi+3FH]
    mov dword [ebx+3FH], ecx
?_2519:
    mov word [esi], 0
    mov eax, dword [?_5539]
    dec eax
    pop edi
    pop esi
    mov dword [?_5539], eax
    pop ebp
    xor eax, eax
    pop ebx
    ret
    nop
    nop
    nop
    nop
    nop
