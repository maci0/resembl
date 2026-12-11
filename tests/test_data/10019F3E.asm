; ---- 10019F3E ----
?_3003:
    mov edx, eax
    mov eax, 8
    and edx, 0FFH
    lea ecx, [esp+10H]
?_3004: cmp eax, edx
    jz ?_3005
    mov eax, dword [ecx+4H]
    add ecx, 4
    cmp eax, ebp
    jnz ?_3004
    jmp ?_3006
?_3005: mov esi, 1
?_3006: mov ebx, dword [esp+34H]
    mov al, byte [ebx+2H]
    cmp al, 6
    jz ?_3007
    cmp al, 7
    jnz ?_3008
?_3007: push edi
    call ?_1326
    add esp, 4
    test eax, eax
    jne ?_3015
?_3008: cmp edi, 377
    je ?_3015
    cmp edi, 378
    je ?_3015
    test esi, esi
    je ?_3015
    mov edx, dword [ebx+178H]
    push edi
    push 0
    push 1
    push edx
    call ?_2482
    mov esi, eax
    add esp, 16
    test esi, esi
    jz ?_3009
    push edi
    call ?_1326
    mov esi, dword [esi+0EH]
    mov eax, dword [esp+40H]
    add esp, 4
    lea ecx, [esi+eax]
    cmp ecx, 3
    jle ?_3013
    mov ebp, 3
    xor eax, eax
    sub ebp, esi
    pop edi
    test ebp, ebp
    setl al
    dec eax
    pop esi
    and eax, ebp
    pop ebp
    pop ebx
    add esp, 32
    ret
?_3009: mov edx, dword [ebx+178H]
    push 5
    push 1
    push edx
    xor esi, esi
    call ?_2482
    add esp, 12
    test eax, eax
    jz ?_3012
?_3010: mov edx, dword [?_5693]
    xor ecx, ecx
    mov cx, word [eax]
    mov eax, ecx
    shl eax, 6
    add edx, eax
    cmp byte [ecx+edx], 9
    jz ?_3011
    inc esi
?_3011: call ?_2461
    test eax, eax
    jnz ?_3010
    cmp esi, 6
    jge ?_3014
?_3012: mov eax, dword [esp+3CH]
    mov ebp, 3
    cmp eax, 3
    jg ?_3014
?_3013: mov ebp, eax
?_3014: xor eax, eax
    pop edi
    test ebp, ebp
    setl al
    dec eax
    pop esi
    and eax, ebp
    pop ebp
    pop ebx
    add esp, 32
    ret
