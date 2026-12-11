; ---- 10016699 ----
?_2513:
    mov eax, dword [esp+18H]
    xor edi, edi
?_2514: cmp dword [esi+2H], eax
    jz ?_2515
    mov ebx, esi
    mov esi, dword [esi+3FH]
    inc edi
    test esi, esi
    jnz ?_2514
    pop edi
    pop esi
    pop ebp
    mov eax, 4294967294
    pop ebx
    ret
