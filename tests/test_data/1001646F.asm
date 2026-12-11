; ---- 1001646F ----
?_2483:
    mov ecx, dword [esp+0CH]
    xor dl, dl
    xor bl, bl
    cmp ecx, eax
    mov dword [?_5387], 32767
    mov dword [?_5388], -1
    mov word [?_5389], -1
    mov byte [?_5390], -1
    mov byte [?_5544], 0
    mov byte [?_5542], dl
    mov byte [?_5543], bl
    mov byte [?_5540], 1
    mov dword [?_5541], eax
    mov dword [?_5670], eax
    jle ?_2495
    push esi
    lea eax, [esp+10H]
    mov esi, ecx
?_2484: add eax, 4
    xor ecx, ecx
    mov cl, byte [eax]
    cmp ecx, 7
    ja ?_2492
    jmp near [?_2496+ecx*4]
?_2485: add eax, 4
    xor ecx, ecx
    mov cx, word [eax]
    mov dword [?_5387], ecx
    jmp ?_2492
?_2486: mov ecx, dword [eax+4H]
    add eax, 4
    mov dword [?_5388], ecx
    jmp ?_2492
?_2487: mov cx, word [eax+4H]
    add eax, 4
    mov word [?_5389], cx
    jmp ?_2492
?_2488: mov cl, byte [eax+4H]
    add eax, 4
    mov byte [?_5390], cl
    jmp ?_2492
?_2489: mov byte [?_5544], 1
    jmp ?_2492
?_2490: mov bl, 1
    jmp ?_2492
?_2491: mov dl, 1
?_2492: dec esi
    jnz ?_2484
    test dl, dl
    mov byte [?_5542], dl
    mov byte [?_5543], bl
    pop esi
    jz ?_2495
    test bl, bl
    jz ?_2493
    push 1
    push ?_5417
    push 2918
    push ?_5397
    call ?_0267
    add esp, 16
    xor eax, eax
    pop ebx
    ret
?_2493: mov eax, dword [?_5669]
?_2494: mov dword [?_5546], eax
    call ?_2461
    pop ebx
    ret
