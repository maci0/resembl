; ---- 100150DD ----
?_2332:
    xor ecx, ecx
    lea esi, [edi+9H]
    or edx, 0FFFFFFFFH
?_2333: mov ebx, dword [esp+18H]
    xor eax, eax
    mov al, byte [esi-1H]
    cmp eax, ebx
    jnz ?_2334
    mov ebx, dword [esp+1CH]
    xor eax, eax
    mov al, byte [esi]
    cmp eax, ebx
    jnz ?_2334
    cmp byte [esi+4H], dl
    jnz ?_2337
?_2334: inc ecx
    add esi, 24
    cmp ecx, 64
    jl ?_2333
    xor ecx, ecx
    lea eax, [edi+0DH]
?_2335: cmp byte [eax], dl
    jz ?_2336
    inc ecx
    add eax, 24
    cmp ecx, 64
    jl ?_2335
    push 1
    push ?_5369
    push 155
    push ?_5370
    call ?_0267
    add esp, 16
    xor eax, eax
    pop edi
    pop esi
    pop ebp
    pop ebx
    ret
?_2336: mov esi, dword [?_5528]
    lea eax, [ecx+ecx*2]
    mov dword [edi+eax*8], esi
    mov eax, dword [?_5528]
    inc eax
    mov dword [?_5528], eax
?_2337: lea ecx, [ecx+ecx*2]
    lea eax, [edi+ecx*8]
    mov ecx, dword [esp+24H]
    test ecx, ecx
    mov word [eax+0AH], bp
    jnz ?_2339
    test ebp, ebp
    mov dword [eax+10H], edx
    jz ?_2338
    mov byte [eax+0DH], 1
    jmp ?_2339
?_2338: mov byte [eax+0DH], dl
?_2339: mov cl, byte [esp+1CH]
    mov dl, byte [esp+18H]
    mov byte [eax+9H], cl
    mov ecx, dword [esp+20H]
    test ecx, ecx
    mov byte [eax+8H], dl
    jz ?_2340
    mov dl, byte [ecx+42H]
    pop edi
    pop esi
    pop ebp
    mov byte [eax+0CH], dl
    pop ebx
    ret
