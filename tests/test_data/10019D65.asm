; ---- 10019D65 ----
?_2984:
    xor ecx, ecx
    mov cl, byte [eax]
    push ecx
    call ?_2693
    mov esi, dword [esp+1CH]
    xor ebx, ebx
    cmp eax, 2
    push esi
    push edi
    sete bl
    call ?_2980
    mov edx, dword [edi+14H]
    push esi
    push 0
    mov ebp, eax
    push 1
    push edx
    mov dword [esp+30H], ebp
    call ?_2482
    add esp, 28
    test eax, eax
    jz ?_2985
    push eax
    push edi
    call ?_2978
    mov ecx, ebp
    add esp, 8
    sub ecx, eax
    mov eax, dword [esp+1CH]
    cmp ecx, eax
    jg ?_3001
    pop edi
    pop esi
    pop ebp
    mov eax, ecx
    pop ebx
    ret
?_2985: mov ecx, dword [?_5693]
    mov eax, esi
    shl eax, 6
    add ecx, eax
    add esi, ecx
    test ebx, ebx
    jz ?_2986
    mov al, byte [esi]
    xor edx, edx
    cmp al, 23
    sete dl
    mov ebp, edx
    jmp ?_2988
?_2986: mov al, byte [esi]
    cmp al, 23
    jz ?_2987
    cmp al, 37
    jz ?_2987
    xor ebp, ebp
    jmp ?_2988
?_2987: mov ebp, 1
?_2988: cmp word [edi], 42
    jne ?_2997
    mov eax, dword [edi+14H]
    push 5
    push 1
    push eax
    xor esi, esi
    call ?_2482
    add esp, 12
    test eax, eax
    jz ?_2995
?_2989: xor ecx, ecx
    mov cx, word [eax]
    mov eax, dword [?_5693]
    mov edx, ecx
    shl edx, 6
    add eax, edx
    add ecx, eax
    test ebx, ebx
    jz ?_2991
    mov al, byte [ecx]
    test ebp, ebp
    jz ?_2990
    cmp al, 23
    jnz ?_2994
    jmp ?_2993
?_2990: cmp al, 23
    jz ?_2994
    jmp ?_2993
?_2991: mov cl, byte [ecx]
    test ebp, ebp
    jz ?_2992
    cmp cl, 23
    jz ?_2993
    cmp cl, 37
    jnz ?_2994
    jmp ?_2993
?_2992: cmp cl, 23
    jz ?_2994
    cmp cl, 37
    jz ?_2994
?_2993: inc esi
?_2994: call ?_2461
    test eax, eax
    jnz ?_2989
?_2995: test ebp, ebp
    jz ?_2996
    xor ecx, ecx
    mov cl, byte [edi+1CH]
    cmp esi, ecx
    jl ?_3000
    pop edi
    pop esi
    pop ebp
    xor eax, eax
    pop ebx
    ret
?_2996: xor edx, edx
    mov dl, byte [edi+1DH]
    cmp esi, edx
    jl ?_3000
    pop edi
    pop esi
    pop ebp
    xor eax, eax
    pop ebx
    ret
?_2997: mov eax, dword [edi+14H]
    push 5
    push 1
    push eax
    xor esi, esi
    call ?_2482
    add esp, 12
    test eax, eax
    jz ?_2999
?_2998: inc esi
    call ?_2461
    test eax, eax
    jnz ?_2998
?_2999: xor ecx, ecx
    mov cl, byte [edi+1CH]
    cmp esi, ecx
    jl ?_3000
    pop edi
    pop esi
    pop ebp
    xor eax, eax
    pop ebx
    ret
?_3000: mov eax, dword [esp+1CH]
    mov ecx, dword [esp+14H]
    cmp ecx, eax
    jge ?_3001
    mov eax, ecx
?_3001: pop edi
    pop esi
    pop ebp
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
