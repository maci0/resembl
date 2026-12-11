; ---- 10017400 ----
?_2649:
    push esi
    push edi
    mov edi, dword [esp+0CH]
    xor ecx, ecx
    mov edx, dword [?_5668]
    push 6
    mov cl, byte [edi]
    push 42
    add edx, ecx
    push 0
    lea eax, [ecx+ecx*2]
    push 2
    shl eax, 4
    add eax, ecx
    lea eax, [eax+eax*2]
    lea esi, [edx+eax*4]
    mov eax, dword [edi+5DH]
    push eax
    call ?_2482
    add esp, 20
    test eax, eax
    jz ?_2655
    mov cl, byte [esi+23DH]
    test cl, cl
    jnz ?_2650
    mov dl, byte [esi+23EH]
    test dl, dl
    jnz ?_2650
    mov dl, byte [esi+23FH]
    test dl, dl
    jz ?_2650
    mov byte [eax+1CH], dl
    jmp ?_2655
?_2650: cmp cl, 2
    jnc ?_2651
    mov ecx, 2
    jmp ?_2652
?_2651: and ecx, 0FFH
?_2652: mov byte [eax+1CH], cl
    mov cl, byte [esi+23EH]
    cmp cl, 2
    jnc ?_2653
    mov ecx, 2
    jmp ?_2654
?_2653: and ecx, 0FFH
?_2654: mov byte [eax+1DH], cl
?_2655: mov ecx, dword [edi+5DH]
    push 6
    push 278
    push 0
    push 2
    push ecx
    call ?_2482
    add esp, 20
    test eax, eax
    jz ?_2656
    mov cl, byte [esi+23DH]
    test cl, cl
    jnz ?_2656
    mov cl, byte [esi+23EH]
    test cl, cl
    jnz ?_2656
    mov cl, byte [esi+23FH]
    test cl, cl
    jz ?_2656
    mov byte [eax+1CH], cl
?_2656: pop edi
    pop esi
    ret
    nop
    nop
    nop
    nop
    nop
    nop
