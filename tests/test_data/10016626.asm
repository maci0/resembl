; ---- 10016626 ----
?_2507:
    mov ecx, dword [esi+14H]
    lea eax, [esi+14H]
    test ecx, ecx
    jz ?_2508
    push eax
    call ?_2520
    add esp, 4
?_2508: push esi
    call ?_2511
    add esp, 4
    test edi, edi
    jnz ?_2509
    mov edx, dword [esi+3FH]
    mov dword [ebp], edx
    jmp ?_2510
?_2509: mov eax, dword [esi+3FH]
    mov dword [ebx+3FH], eax
?_2510:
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
