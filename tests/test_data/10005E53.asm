; ---- 10005E53 ----
?_0578:
    mov ebx, dword [esp+12CH]
    mov ecx, 1
    lea eax, [esp+58H]
    mov ebp, dword [ebx]
    mov dword [esp+10H], ebp
?_0579: cmp dword [eax], edi
    jnz ?_0580
    inc ecx
    add eax, 4
    cmp ecx, 15
    jbe ?_0579
?_0580: mov eax, ecx
    cmp ebp, ecx
    mov dword [esp+14H], eax
    jnc ?_0581
    mov dword [esp+10H], ecx
    mov ebp, ecx
?_0581: mov edx, 15
    lea esi, [esp+90H]
?_0582: cmp dword [esi], edi
    jnz ?_0583
    dec edx
    sub esi, 4
    cmp edx, edi
    jnz ?_0582
?_0583: cmp ebp, edx
    mov dword [esp+2CH], edx
    jbe ?_0584
    mov dword [esp+10H], edx
    mov ebp, edx
?_0584: mov esi, 1
    mov dword [ebx], ebp
    shl esi, cl
    cmp ecx, edx
    jnc ?_0586
    lea ebx, [esp+ecx*4+54H]
?_0585: sub esi, dword [ebx]
    js ?_0587
    inc ecx
    add ebx, 4
    shl esi, 1
    cmp ecx, edx
    jc ?_0585
?_0586: lea ecx, [edx*4]
    mov dword [esp+20H], ecx
    mov ebx, dword [esp+ecx+54H]
    lea ecx, [esp+ecx+54H]
    sub esi, ebx
    mov dword [esp+44H], esi
    jns ?_0588
?_0587: pop edi
    pop esi
    pop ebp
    mov eax, 4294967293
    pop ebx
    add esp, 256
    ret
