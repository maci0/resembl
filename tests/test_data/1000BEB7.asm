; ---- 1000BEB7 ----
?_1278:
    lea eax, [ebp+ebp*2]
    lea edx, [eax+eax*8]
    lea edx, [edx+edx*4]
    shl edx, 2
    cmp byte [?_5633+edx], 15
    jnz ?_1279
    dec dword [?_5531]
?_1279: push esi
    lea esi, [?_5632+edx]
    push edi
    mov ecx, 135
    xor eax, eax
    mov edi, esi
    rep stosd
    or eax, 0FFFFFFFFH
    mov word [esi], -1
    mov dword [?_5634+edx], eax
    lea edx, [?_5643+edx]
    mov ecx, 8
    mov edi, edx
    rep stosd
    mov ecx, dword [?_5531]
    mov dl, 1
    inc ecx
    mov word [esi], bp
    mov dword [?_5531], ecx
    mov ecx, dword [esp+10H]
    mov dword [esi+170H], ecx
    mov dword [esi+16CH], ecx
    mov ecx, dword [?_5380]
    mov byte [esi+2H], bl
    mov dword [esi+4H], ecx
    inc ecx
    mov dword [?_5380], ecx
    mov ecx, dword [esp+1CH]
    mov dword [esi+1F0H], ebx
    mov dword [esi+210H], eax
    mov byte [esi+215H], bl
    mov byte [esi+216H], bl
    mov byte [esi+217H], bl
    mov byte [esi+218H], dl
    mov dword [esi+1E4H], 1065353216
    mov byte [esi+8H], 100
    movzx cx, byte [ecx+10H]
    mov word [esi+0AH], cx
    mov byte [esi+164H], 82
    mov byte [esi+166H], bl
    mov byte [esi+165H], bl
    mov byte [esi+1F4H], bl
    mov dword [esi+190H], 4
    mov dword [esi+194H], ebx
    mov byte [esi+0DH], dl
    mov dword [esi+18CH], eax
    mov dword [esi+20CH], eax
    mov word [esi+50H], 32767
    xor edi, edi
?_1280: push 64
    call ?_3022
    add al, 84
    add esp, 4
    mov byte [esi+edi+80H], al
    inc edi
    cmp edi, 5
    jl ?_1280
    mov byte [esi+9H], bl
    mov dword [esi+1CH], 1148846080
    call ?_3025
    fmul dword [?_4920]
    mov dword [esi+20H], 1094713344
    fadd dword [?_4919]
    fsub dword [?_4918]
    fstp dword [esi+14H]
    fld dword [esi+1CH]
    fmul dword [?_4917]
    call ?_3298
    push eax
    call ?_3022
    and eax, 0FFFFH
    mov edx, dword [esi+1CH]
    mov dword [esp+18H], eax
    add esp, 4
    fild dword [esp+14H]
    fld dword [esi+1CH]
    fmul dword [?_4916]
    mov dword [esi+18H], edx
    mov dword [esp+14H], ebx
    xor edi, edi
    faddp st1, st(0)
    fld dword [esi+1CH]
    fmul dword [?_4915]
    fsubp st1, st(0)
    fstp dword [esi+10H]
?_1281: xor eax, eax
    push 64
    mov ax, word [esi]
    lea ebp, [eax+edi]
    call ?_3022
    sub al, 32
    mov edx, dword [esp+18H]
    mov byte [?_5674+ebp], al
    xor eax, eax
    mov ax, word [esi]
    mov byte [?_5691+ebp], bl
    push 64
    lea ecx, [eax+eax*2]
    shl ecx, 8
    lea ebp, [ecx+edx]
    call ?_3022
    mov edx, dword [esp+1CH]
    add esp, 8
    sub al, 32
    add edi, 768
    inc edx
    cmp edi, 589824
    mov byte [?_5674+ebp], al
    mov byte [?_5691+ebp], bl
    mov dword [esp+14H], edx
    jl ?_1281
    mov eax, dword [esp+10H]
    cmp dword [eax+65H], ebx
    jnz ?_1282
    push ?_5246
    push 60
    call ?_0640
    mov ecx, dword [esp+18H]
    add esp, 8
    mov dword [ecx+65H], eax
?_1282: mov edx, dword [esp+10H]
    mov ecx, 15
    xor eax, eax
    push 255
    mov edi, dword [edx+65H]
    push ebx
    rep stosd
    mov eax, dword [esp+18H]
    mov edx, dword [esi+4H]
    mov edi, dword [esp+24H]
    push 6
    mov ecx, dword [eax+65H]
    xor eax, eax
    push 2
    mov dword [ecx], edx
    mov al, byte [edi+0FH]
    mov dword [esp+2CH], eax
    mov ecx, dword [esp+20H]
    fild dword [esp+2CH]
    mov edx, dword [ecx+65H]
    fmul dword [?_4913]
    fadd dword [?_4910]
    fmul dword [?_4914]
    fstp dword [edx+4H]
    mov eax, dword [esp+20H]
    mov dl, byte [edi+0CH]
    mov ecx, dword [eax+65H]
    mov byte [ecx+8H], dl
    mov eax, dword [esp+20H]
    mov dl, byte [edi+0DH]
    mov ecx, dword [eax+65H]
    mov byte [ecx+9H], dl
    mov eax, dword [esp+20H]
    mov dl, byte [edi+0EH]
    mov ecx, dword [eax+65H]
    mov byte [ecx+0AH], dl
    mov eax, dword [esp+20H]
    mov dl, byte [edi+0FH]
    mov ecx, dword [eax+65H]
    mov byte [ecx+0BH], dl
    mov eax, dword [esp+20H]
    mov edx, dword [edi+14H]
    mov ecx, dword [eax+65H]
    mov dword [ecx+0CH], edx
    mov eax, dword [esp+20H]
    mov ecx, dword [eax+5DH]
    push ecx
    call ?_2482
    mov ebp, eax
    add esp, 20
    cmp ebp, ebx
    jz ?_1284
    mov eax, dword [ebp+14H]
    cmp eax, ebx
    jz ?_1284
?_1283: xor edx, edx
    mov dx, word [eax]
    lea eax, [ebp+14H]
    push edx
    push eax
    call ?_2502
    mov eax, dword [ebp+14H]
    add esp, 8
    cmp eax, ebx
    jnz ?_1283
?_1284: mov eax, dword [esp+10H]
    mov edx, dword [edi+20H]
    cmp ebp, ebx
    mov ecx, dword [eax+65H]
    mov dword [ecx+10H], edx
    jz ?_1285
    mov eax, dword [edi+14H]
    mov ecx, dword [ebp+2H]
    push 2
    push eax
    push ecx
    call ?_2564
    add esp, 12
?_1285: xor edx, edx
    mov dl, byte [?_5532]
    push edx
    call ?_2440
    mov eax, dword [esi+1CCH]
    add esp, 4
    or al, 04H
    mov dword [esi+1CCH], eax
    xor eax, eax
    mov ax, word [esi]
    pop edi
    pop esi
    pop ebp
    pop ebx
    add esp, 8
    ret
    nop
    nop
    nop
    nop
    nop
    nop
?_1286: mov eax, dword [esp+4H]
    mov ecx, dword [eax+8H]
    cmp ecx, 3
    ja ?_1291
    jmp near [?_1292+ecx*4]
?_1287: fld dword [eax+10H]
    fmul dword [?_4911]
    call ?_3298
    mov ecx, dword [esp+8H]
    mov byte [ecx+8H], al
    mov eax, 1
    ret
?_1288: fld dword [eax+10H]
    fmul dword [?_4911]
    call ?_3298
    mov edx, dword [esp+8H]
    mov byte [edx+9H], al
    mov eax, 1
    ret
?_1289: fld dword [eax+10H]
    fmul dword [?_4911]
    call ?_3298
    mov ecx, dword [esp+8H]
    mov byte [ecx+0AH], al
    mov eax, 1
    ret
?_1290: fld dword [eax+10H]
    fmul dword [?_4911]
    call ?_3298
    mov edx, dword [esp+8H]
    mov byte [edx+0BH], al
    mov eax, 1
    ret
