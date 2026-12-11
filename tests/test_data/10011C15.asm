; ---- 10011C15 ----
?_2044:
    mov eax, dword [esi+8H]
    xor ebx, ebx
    push eax
    push ebx
    lea ecx, [esp+20H]
    push ebx
    push ecx
    call ?_2425
    mov edx, dword [esp+28H]
    add esp, 16
    cmp edx, ebx
    je ?_2065
    mov ax, word [edx+27H]
    cmp ax, 65535
    je ?_2065
    and eax, 0FFFFH
    lea eax, [eax+eax*2]
    lea eax, [eax+eax*4]
    lea eax, [eax+eax*8]
    lea ecx, [?_5632+eax*4]
    mov eax, dword [?_5547]
    cmp ecx, eax
    je ?_2065
    xor ecx, ecx
    mov edi, dword [?_5668]
    mov cl, byte [edx]
    add edi, ecx
    lea eax, [ecx+ecx*2]
    shl eax, 4
    add eax, ecx
    lea eax, [eax+eax*2]
    cmp byte [edi+eax*4], 29
    jz ?_2045
    pop edi
    pop esi
    pop ebp
    mov eax, 4294967294
    pop ebx
    add esp, 16
    ret
?_2045: mov edi, dword [edx+65H]
    cmp edi, ebx
    jnz ?_2046
    pop edi
    pop esi
    pop ebp
    mov eax, 4294967293
    pop ebx
    add esp, 16
    ret
?_2046: mov ecx, dword [esi+0CH]
    push ecx
    push edi
    call ?_1891
    add esp, 8
    test eax, eax
    jnz ?_2047
    pop edi
    pop esi
    pop ebp
    mov eax, 4294967292
    pop ebx
    add esp, 16
    ret
?_2047: mov dl, byte [esi+10H]
    mov eax, dword [esi+0CH]
    push edx
    push eax
    push edi
    call ?_1900
    add esp, 12
    cmp eax, ebx
    mov dword [esp+1CH], eax
    jnz ?_2048
    pop edi
    pop esi
    pop ebp
    mov eax, 65535
    pop ebx
    add esp, 16
    ret
?_2048: mov edx, dword [esi+0CH]
    xor ecx, ecx
    mov edx, dword [?_4926+edx*4]
    cmp edx, ebx
    jle ?_2055
    mov esi, dword [esi+11H]
    mov eax, dword [eax+10H]
?_2049: mov ebp, dword [eax]
    mov edi, eax
    cmp ebp, esi
    mov dword [esp+10H], edi
    jz ?_2050
    inc ecx
    add eax, 68
    cmp ecx, edx
    jl ?_2049
?_2050: cmp edi, ebx
    jz ?_2055
    cmp dword [edi], esi
    jnz ?_2055
    xor esi, esi
    mov eax, ?_5632
?_2051:
    cmp word [eax], -1
    jz ?_2052
    add eax, 540
    inc esi
    cmp eax, ?_5656
    jl ?_2051
?_2052: cmp esi, 768
    jnz ?_2056
    xor esi, esi
    mov eax, ?_5633
?_2053: cmp byte [eax], 15
    jz ?_2054
    add eax, 540
    inc esi
    cmp eax, ?_5657
    jl ?_2053
?_2054: cmp esi, 768
    jnz ?_2056
    push 1
    push ?_5337
    push 1775
    push ?_5336
    call ?_0267
    add esp, 16
?_2055: pop edi
    pop esi
    pop ebp
    mov eax, 65535
    pop ebx
    add esp, 16
    ret
?_2056: lea eax, [esi+esi*2]
    lea edx, [eax+eax*4]
    lea edx, [edx+edx*8]
    shl edx, 2
    cmp byte [?_5633+edx], 15
    jnz ?_2057
    dec dword [?_5531]
?_2057: lea ebp, [?_5632+edx]
    mov ecx, 135
    xor eax, eax
    mov edi, ebp
    rep stosd
    or eax, 0FFFFFFFFH
    mov word [ebp], -1
    mov dword [?_5634+edx], eax
    lea edx, [?_5643+edx]
    mov ecx, 8
    mov edi, edx
    rep stosd
    mov ecx, dword [esp+18H]
    mov edi, dword [?_5531]
    mov dword [ebp+170H], ecx
    mov dword [ebp+16CH], ecx
    mov ecx, dword [?_5380]
    inc edi
    mov dword [ebp+4H], ecx
    inc ecx
    mov dword [?_5380], ecx
    mov ecx, dword [esp+24H]
    mov dl, 1
    mov word [ebp], si
    mov dword [?_5531], edi
    mov byte [ebp+2H], 20
    mov dword [ebp+1F0H], ebx
    mov dword [ebp+210H], eax
    mov byte [ebp+215H], bl
    mov byte [ebp+216H], bl
    mov byte [ebp+217H], bl
    mov byte [ebp+218H], dl
    mov dword [ebp+1E4H], 1065353216
    mov byte [ebp+8H], 100
    mov word [ebp+0AH], 16
    mov byte [ebp+164H], bl
    mov byte [ebp+166H], bl
    mov cl, byte [ecx+15H]
    mov byte [ebp+165H], cl
    mov byte [ebp+1F4H], bl
    mov dword [ebp+190H], 4
    mov dword [ebp+194H], ebx
    mov byte [ebp+0DH], dl
    mov dword [ebp+18CH], eax
    mov dword [ebp+20CH], eax
    mov word [ebp+50H], 32767
    xor ecx, ecx
?_2058: mov edx, dword [esp+10H]
    mov dl, byte [edx+ecx+24H]
    shr dl, 1
    mov byte [ecx+ebp+80H], dl
    inc ecx
    cmp ecx, 5
    jl ?_2058
    mov esi, dword [esp+10H]
    lea edx, [ebp+30H]
    mov cl, byte [esi+38H]
    lea edi, [esi+4H]
    mov byte [ebp+9H], cl
    mov ecx, eax
    xor eax, eax
    repne scasb
    not ecx
    sub edi, ecx
    mov eax, ecx
    mov esi, edi
    mov edi, edx
    lea edx, [ebp+40H]
    shr ecx, 2
    rep movsd
    mov ecx, eax
    xor eax, eax
    and ecx, 03H
    rep movsb
    mov ecx, dword [esp+10H]
    lea edi, [ecx+14H]
    or ecx, 0FFFFFFFFH
    repne scasb
    not ecx
    sub edi, ecx
    mov eax, ecx
    mov esi, edi
    mov edi, edx
    shr ecx, 2
    rep movsd
    mov ecx, eax
    and ecx, 03H
    rep movsb
    mov dword [ebp+10H], ebx
    call ?_3024
    fmul dword [?_4936]
    mov dword [ebp+18H], ebx
    mov dword [ebp+1CH], 1148846080
    mov dword [ebp+20H], ebx
    mov dword [ebp+24H], ebx
    fadd dword [?_4935]
    mov word [ebp+28H], bx
    mov dword [ebp+2CH], ebx
    mov dword [esp+14H], ebx
    xor esi, esi
    fdivr dword [?_4906]
    fstp dword [ebp+14H]
?_2059: xor ecx, ecx
    push 64
    mov cx, word [ebp]
    lea edi, [ecx+esi]
    call ?_3022
    sub al, 32
    mov byte [?_5691+edi], bl
    mov byte [?_5674+edi], al
    xor eax, eax
    mov ax, word [ebp]
    push 64
    lea edx, [eax+eax*2]
    mov eax, dword [esp+1CH]
    shl edx, 8
    lea edi, [edx+eax]
    call ?_3022
    mov edx, dword [esp+1CH]
    add esp, 8
    sub al, 32
    add esi, 768
    inc edx
    cmp esi, 589824
    mov byte [?_5674+edi], al
    mov byte [?_5691+edi], bl
    mov dword [esp+14H], edx
    jl ?_2059
    mov ecx, dword [esp+10H]
    mov edi, dword [esp+1CH]
    mov esi, dword [ecx]
    mov eax, dword [edi+4H]
    cmp esi, eax
    jnz ?_2063
    mov edx, dword [esp+24H]
    mov eax, dword [edx+0CH]
    mov edx, dword [?_4926+eax*4]
    cmp edx, ebx
    jle ?_2062
    mov eax, dword [edi+10H]
?_2060: mov ecx, dword [eax]
    cmp ecx, -1
    jz ?_2061
    cmp ecx, esi
    jnz ?_2064
?_2061: inc ebx
    add eax, 68
    cmp ebx, edx
    jl ?_2060
?_2062: mov dword [edi+4H], -1
    mov word [edi+8H], -1
?_2063: mov edx, dword [esp+10H]
    mov ecx, 17
    xor eax, eax
    mov edi, edx
    rep stosd
    mov dword [edx], -1
    mov ax, word [ebp]
    pop edi
    pop esi
    pop ebp
    pop ebx
    add esp, 16
    ret
?_2064: mov ecx, dword [eax]
    mov dword [edi+4H], ecx
    jmp ?_2063
