; ---- 10005EF6 ----
?_0588:
    add ebx, esi
    mov dword [esp+98H], edi
    mov dword [ecx], ebx
    xor ecx, ecx
    dec edx
    jz ?_0590
    xor ebx, ebx
?_0589: add ecx, dword [esp+ebx+58H]
    add ebx, 4
    dec edx
    mov dword [esp+ebx+98H], ecx
    jnz ?_0589
?_0590: mov edx, dword [esp+114H]
    xor ebx, ebx
?_0591: mov ecx, dword [edx]
    add edx, 4
    cmp ecx, edi
    mov dword [esp+1CH], edx
    jz ?_0592
    mov edx, dword [esp+ecx*4+94H]
    mov esi, dword [esp+138H]
    lea ecx, [esp+ecx*4+94H]
    mov dword [esi+edx*4], ebx
    mov esi, dword [esp+44H]
    inc edx
    mov dword [ecx], edx
    mov edx, dword [esp+1CH]
?_0592: mov ecx, dword [esp+118H]
    inc ebx
    cmp ebx, ecx
    jc ?_0591
    mov ecx, dword [esp+20H]
    mov ebx, ebp
    neg ebx
    mov edx, dword [esp+ecx+94H]
    mov ecx, dword [esp+138H]
    mov dword [esp+1CH], ecx
    mov ecx, dword [esp+2CH]
    cmp eax, ecx
    mov dword [esp+118H], edx
    mov dword [esp+38H], edi
    mov dword [esp+94H], edi
    mov dword [esp+18H], -1
    mov dword [esp+0D4H], edi
    mov dword [esp+40H], edi
    mov dword [esp+3CH], edi
    jg ?_0615
    mov esi, dword [esp+34H]
    lea edx, [eax-1H]
    lea ecx, [esp+eax*4+54H]
    mov dword [esp+20H], edx
    mov dword [esp+28H], ecx
?_0593: mov edx, dword [esp+28H]
    mov edx, dword [edx]
    mov ecx, edx
    dec edx
    test ecx, ecx
    mov dword [esp+24H], edx
    je ?_0614
    jmp ?_0595
?_0594: mov edx, dword [esp+24H]
?_0595: lea ecx, [ebx+ebp]
    cmp eax, ecx
    jle ?_0603
    inc edx
    mov dword [esp+50H], edx
    jmp ?_0597
?_0596: mov ebp, dword [esp+10H]
    mov eax, dword [esp+14H]
?_0597: mov edx, dword [esp+18H]
    add ebx, ebp
    inc edx
    add ecx, ebp
    mov dword [esp+18H], edx
    mov edx, dword [esp+2CH]
    sub edx, ebx
    mov dword [esp+48H], ecx
    cmp edx, ebp
    jbe ?_0598
    mov edx, ebp
?_0598: mov edi, dword [esp+50H]
    mov ecx, eax
    sub ecx, ebx
    mov eax, 1
    shl eax, cl
    cmp eax, edi
    jbe ?_0600
    mov ebp, dword [esp+24H]
    or edi, 0FFFFFFFFH
    sub edi, ebp
    mov ebp, dword [esp+28H]
    add eax, edi
    cmp ecx, edx
    jnc ?_0600
    inc ecx
    cmp ecx, edx
    jnc ?_0600
?_0599: mov edi, dword [ebp+4H]
    add ebp, 4
    shl eax, 1
    cmp eax, edi
    jbe ?_0600
    sub eax, edi
    inc ecx
    cmp ecx, edx
    jc ?_0599
?_0600: mov ebp, dword [esp+134H]
    mov edx, 1
    shl edx, cl
    mov eax, dword [ebp]
    mov dword [esp+3CH], edx
    add edx, eax
    cmp edx, 1440
    ja ?_0616
    mov edi, dword [esp+130H]
    mov dword [ebp], edx
    mov edx, dword [esp+18H]
    lea eax, [edi+eax*8]
    mov edi, dword [esp+18H]
    test edx, edx
    lea edi, [esp+edi*4+0D4H]
    mov dword [esp+40H], eax
    mov dword [esp+4CH], edi
    mov dword [edi], eax
    jz ?_0601
    mov edi, dword [esp+38H]
    mov eax, dword [esp+10H]
    mov esi, dword [esp+40H]
    mov byte [esp+30H], cl
    mov ecx, ebx
    mov dword [esp+edx*4+94H], edi
    mov edx, dword [esp+4CH]
    mov byte [esp+31H], al
    sub ecx, eax
    mov eax, edi
    shr eax, cl
    mov ecx, dword [edx-4H]
    mov edx, dword [esp+30H]
    sub esi, ecx
    sar esi, 3
    sub esi, eax
    mov dword [ecx+eax*8], edx
    mov dword [ecx+eax*8+4H], esi
    jmp ?_0602
?_0601: mov ecx, dword [esp+128H]
    mov edi, dword [esp+38H]
    mov dword [ecx], eax
?_0602: mov ecx, dword [esp+48H]
    mov eax, dword [esp+14H]
    cmp eax, ecx
    jg ?_0596
?_0603: mov ecx, dword [esp+138H]
    mov dl, al
    mov ebp, dword [esp+1CH]
    sub dl, bl
    mov byte [esp+31H], dl
    mov edx, dword [esp+118H]
    lea ecx, [ecx+edx*4]
    cmp ebp, ecx
    jc ?_0604
    mov byte [esp+30H], -64
    jmp ?_0607
?_0604: mov esi, dword [ebp]
    mov ecx, dword [esp+11CH]
    cmp esi, ecx
    jnc ?_0605
    cmp esi, 256
    sbb dl, dl
    and dl, 0FFFFFFA0H
    add dl, 96
    mov byte [esp+30H], dl
    jmp ?_0606
?_0605: sub esi, ecx
    mov ecx, dword [esp+124H]
    shl esi, 2
    mov dl, byte [esi+ecx]
    mov ecx, dword [esp+120H]
    add dl, 80
    mov esi, dword [esi+ecx]
    mov byte [esp+30H], dl
?_0606: add ebp, 4
    mov dword [esp+1CH], ebp
?_0607: mov ecx, eax
    mov edx, 1
    sub ecx, ebx
    mov eax, edi
    shl edx, cl
    mov ecx, ebx
    shr eax, cl
    cmp eax, dword [esp+3CH]
    jnc ?_0609
    mov ecx, dword [esp+40H]
    lea ecx, [ecx+eax*8]
?_0608: mov ebp, dword [esp+30H]
    add eax, edx
    mov dword [ecx], ebp
    lea ebp, [edx*8]
    mov dword [ecx+4H], esi
    add ecx, ebp
    cmp eax, dword [esp+3CH]
    jc ?_0608
?_0609: mov ecx, dword [esp+20H]
    mov eax, 1
    shl eax, cl
    test edi, eax
    jz ?_0611
?_0610: xor edi, eax
    shr eax, 1
    test edi, eax
    jnz ?_0610
?_0611: mov edx, dword [esp+18H]
    mov ebp, 1
    mov ecx, ebx
    xor edi, eax
    shl ebp, cl
    mov ecx, dword [esp+edx*4+94H]
    lea eax, [esp+edx*4+94H]
    mov dword [esp+38H], edi
    dec ebp
    and ebp, edi
    cmp ebp, ecx
    jz ?_0613
?_0612: mov ebp, dword [esp+10H]
    dec edx
    sub ebx, ebp
    mov ebp, 1
    mov ecx, ebx
    sub eax, 4
    shl ebp, cl
    mov ecx, dword [eax]
    dec ebp
    and ebp, edi
    cmp ebp, ecx
    jnz ?_0612
    mov dword [esp+18H], edx
?_0613: mov eax, dword [esp+24H]
    mov ebp, dword [esp+10H]
    mov edx, eax
    dec eax
    mov dword [esp+24H], eax
    mov eax, dword [esp+14H]
    test edx, edx
    jne ?_0594
?_0614: mov ecx, dword [esp+28H]
    mov edx, dword [esp+20H]
    add ecx, 4
    inc eax
    mov dword [esp+28H], ecx
    mov ecx, dword [esp+2CH]
    inc edx
    cmp eax, ecx
    mov dword [esp+14H], eax
    mov dword [esp+20H], edx
    jle ?_0593
    mov esi, dword [esp+44H]
    xor edi, edi
?_0615: cmp esi, edi
    je ?_0577
    cmp dword [esp+2CH], 1
    je ?_0577
    pop edi
    pop esi
    pop ebp
    mov eax, 4294967291
    pop ebx
    add esp, 256
    ret
