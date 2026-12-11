; ---- 10014CE1 ----
?_2291:
    mov edi, dword [esp+14H]
    mov edx, dword [edi+18H]
    test edx, edx
    je ?_2296
    xor ecx, ecx
    mov eax, ?_5762
?_2292: cmp dword [eax], edx
    jz ?_2293
    add eax, 2507364
    inc ecx
    cmp eax, ?_5771
    jl ?_2292
    push edi
    push ebx
    mov byte [edi], 2
    call ?_1110
    add esp, 8
    inc eax
    neg eax
    sbb eax, eax
    pop edi
    neg eax
    pop esi
    dec eax
    pop ebx
    ret
?_2293: mov eax, ecx
    push edi
    shl eax, 4
    add eax, ecx
    shl eax, 8
    add eax, ecx
    shl eax, 4
    add eax, ecx
    lea esi, [eax+eax*8]
    shl esi, 2
    lea eax, [?_5761+esi]
    push eax
    call ?_1110
    add esp, 8
    cmp eax, -1
    jnz ?_2295
?_2294: pop edi
    pop esi
    or eax, 0FFFFFFFFH
    pop ebx
    ret
?_2295: mov ecx, dword [?_5762+esi]
    mov eax, dword [ebx+4H]
    cmp ecx, eax
    jz ?_2299
    push edi
    push ebx
    call ?_1110
    add esp, 8
    cmp eax, -1
    jnz ?_2299
    pop edi
    pop esi
    or eax, eax
    pop ebx
    ret
?_2296: mov esi, ?_5761
?_2297: mov eax, dword [esi]
    test al, 01H
    jz ?_2298
    test ah, 02H
    jz ?_2298
    push edi
    push esi
    call ?_1110
    add esp, 8
    cmp eax, -1
    jz ?_2294
?_2298: add esi, 2507364
    cmp esi, ?_5770
    jl ?_2297
?_2299: pop edi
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
